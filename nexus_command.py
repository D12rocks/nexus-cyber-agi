#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════════╗
║          NEXUS COMMAND CENTER — v2.2                            ║
║    One command. Full system. Live TUI. Built-in AI Agent.       ║
║                                                                  ║
║  Usage:                                                          ║
║    python nexus_command.py              # Full live mode         ║
║    python nexus_command.py --paper      # Paper trading mode     ║
║    python nexus_command.py --no-ssh     # Skip SSH tunnel        ║
║    python nexus_command.py --research-only  # Researcher only   ║
╚══════════════════════════════════════════════════════════════════╝
"""

import argparse
import json
import os
import queue
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

# ── Rich ─────────────────────────────────────────────────────────
try:
    from rich.console import Console, Group
    from rich.layout import Layout
    from rich.live import Live
    from rich.panel import Panel
    from rich.table import Table
    from rich.text import Text
    from rich.prompt import Prompt
    from rich import box
except ImportError:
    subprocess.run([sys.executable, "-m", "pip", "install", "rich", "-q"],
                   capture_output=True)
    from rich.console import Console, Group
    from rich.layout import Layout
    from rich.live import Live
    from rich.panel import Panel
    from rich.table import Table
    from rich.text import Text
    from rich import box

console = Console()

# ── Paths ─────────────────────────────────────────────────────────
BASE_DIR       = Path(__file__).parent
REPORT_FILE    = BASE_DIR / "nutana_alpha_report.json"
STATE_FILE     = BASE_DIR / "nexus_state.json"
AGENT_FILE     = BASE_DIR / "nexus_agent.py"

RESEARCHER_BASE = [sys.executable,
                   str(BASE_DIR / "nexus_alpha/research/nexus_super_researcher.py")]
EXECUTOR_CMD    = [sys.executable, str(BASE_DIR / "nexus_super_executor.py")]

SSH_KEY        = str(Path.home() / "Downloads/SSH Key Apr 15 2026.key")
SSH_HOST       = "ubuntu@140.245.9.0"
SSH_TUNNEL_CMD = ["ssh", "-i", SSH_KEY, "-L", "5001:10.0.0.6:5001",
                  "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
                  "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=3",
                  "-o", "ExitOnForwardFailure=yes", "-o", "TCPKeepAlive=yes",
                  "-N", SSH_HOST]

# ── Global state ──────────────────────────────────────────────────
# NOTE: _lock is ONLY used from non-signal-handler threads.
# kill_all() deliberately does NOT use _lock to avoid deadlock on Ctrl+C.
_lock    = threading.Lock()
_procs:     dict[str, subprocess.Popen] = {}
_log_lines: dict[str, list[str]] = {
    "researcher": [], "executor": [], "tunnel": [], "system": [], "agent": []
}
_status: dict[str, str] = {
    "tunnel":     "⬜ Starting",
    "researcher": "⬜ Starting",
    "executor":   "⬜ Starting",
    "openalgo":   "⬜ Checking",
}
_agent_history:  list[dict] = []
_agent_input_q:  queue.Queue = queue.Queue()
_agent_thinking: bool = False
_agent_mod       = None          # loaded nexus_agent module
_shutdown_flag   = threading.Event()
_offsets         = {"researcher": 0, "executor": 0, "agent": 0}
MAX_LOG = 300
PANEL_HEIGHTS = {"researcher": 16, "executor": 16, "agent": 18}


# ── Helpers ───────────────────────────────────────────────────────
def ist_now() -> datetime:
    return datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)

def ts() -> str:
    return ist_now().strftime("%H:%M:%S")

def log(name: str, line: str):
    """Thread-safe log append. Never called from signal/interrupt context."""
    try:
        clean = line.replace("\x00", "").strip()
        if not clean:
            return
        with _lock:
            _log_lines[name].append(f"[{ts()}] {clean}")
            if len(_log_lines[name]) > MAX_LOG:
                _log_lines[name] = _log_lines[name][-MAX_LOG:]
    except Exception:
        pass

def _safe_float(v, default=0.0) -> float:
    try:
        return float(str(v).replace("₹", "").replace(",", "").strip())
    except Exception:
        return default

def read_report() -> dict:
    try:
        if REPORT_FILE.exists():
            with open(REPORT_FILE) as f:
                return json.load(f)
    except Exception:
        pass
    return {}

def read_state() -> dict:
    try:
        if STATE_FILE.exists():
            with open(STATE_FILE) as f:
                return json.load(f)
    except Exception:
        pass
    return {}

def archive_old_reports():
    """Archive old reports to prevent executor from acting on stale data."""
    if REPORT_FILE.exists():
        mtime = os.path.getmtime(REPORT_FILE)
        last_modified = datetime.fromtimestamp(mtime)
        if last_modified.date() < datetime.now().date():
            archive_name = BASE_DIR / f"nexus_alpha/scans/archive_{last_modified.strftime('%Y%m%d')}.json"
            os.makedirs(BASE_DIR / "nexus_alpha/scans", exist_ok=True)
            import shutil
            shutil.move(REPORT_FILE, archive_name)
            log("system", f"⚠️ Archived yesterday's stale report: {archive_name.name}")
    
    # Also clean state bridge
    if STATE_FILE.exists():
        os.remove(STATE_FILE)


# ═══════════════════════════════════════════════════════════════════
#  PROCESS MANAGEMENT
# ═══════════════════════════════════════════════════════════════════
def stream_output(proc: subprocess.Popen, name: str):
    try:
        for raw in proc.stdout:
            if _shutdown_flag.is_set():
                break
            log(name, raw.rstrip())
    except Exception:
        pass


def start_process(name: str, cmd: list, env: dict = None,
                  cwd: str = None) -> subprocess.Popen:
    proc_env = os.environ.copy()
    if env:
        proc_env.update(env)
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, bufsize=1, env=proc_env, cwd=cwd or str(BASE_DIR),
    )
    _procs[name] = proc
    threading.Thread(target=stream_output, args=(proc, name), daemon=True).start()
    log("system", f"Started {name} (pid={proc.pid})")
    return proc


def kill_all():
    """Terminate all subprocesses. MUST NOT acquire _lock (called in exception handlers)."""
    _shutdown_flag.set()
    for proc in list(_procs.values()):
        try:
            proc.terminate()
        except Exception:
            pass


def process_watcher(args, base_env):
    while True:
        if _shutdown_flag.is_set():
            return
        time.sleep(30)
        for name, cmd in [("researcher", _researcher_cmd),
                          ("executor",   EXECUTOR_CMD)]:
            if args.research_only and name == "executor":
                continue
            if _shutdown_flag.is_set():
                return
            proc = _procs.get(name)
            if proc and proc.poll() is not None:
                rc = proc.returncode
                log("system", f"⚠️ {name} exited (rc={rc}). Restart in 10s…")
                with _lock:
                    _status[name] = f"🟡 Restarting (rc={rc})"
                time.sleep(10)
                if _shutdown_flag.is_set():
                    return
                new_proc = start_process(name, cmd, env=base_env)
                with _lock:
                    _status[name] = "🟢 Running"
                log("system", f"✅ {name} restarted (pid={new_proc.pid})")


# ═══════════════════════════════════════════════════════════════════
#  SSH TUNNEL
# ═══════════════════════════════════════════════════════════════════
def ssh_tunnel_manager():
    retries = 0
    while not _shutdown_flag.is_set():
        with _lock:
            _status["tunnel"] = "🟡 Connecting…"
        
        # ── Pre-check: Ensure port 5001 is clear ──
        try:
            # More robust port-clearing logic
            import subprocess
            pids = subprocess.check_output(["lsof", "-ti", ":5001"], text=True).split()
            for pid in pids:
                subprocess.run(["kill", "-9", pid], stderr=subprocess.DEVNULL)
                log("system", f"Killed zombie process {pid} on port 5001")
        except subprocess.CalledProcessError:
            pass # Port already clear
        except Exception as e:
            log("system", f"Port clear error: {e}")

        log("tunnel", f"SSH tunnel attempt #{retries + 1}")
        proc = start_process("tunnel", SSH_TUNNEL_CMD)
        retries += 1
        time.sleep(12)  # Increased from 8s to 12s for remote latency
        
        # ── Verification Check ──
        tunnel_alive = False
        if proc.poll() is None:
            try:
                # Try to reach OpenAlgo via the tunnel
                import urllib.request
                with urllib.request.urlopen("http://127.0.0.1:5001/", timeout=5) as r:
                    if r.status == 200:
                        tunnel_alive = True
            except:
                pass

        if proc.poll() is None and tunnel_alive:
            with _lock:
                _status["tunnel"] = "🟢 Connected"
            log("tunnel", "SSH tunnel UP and responding ✅")
            proc.wait()
            with _lock:
                _status["tunnel"] = "🔴 Dropped"
            log("tunnel", "Tunnel dropped — reconnecting in 5s…")
            time.sleep(5)
        else:
            if proc.poll() is None:
                proc.terminate() # Kill unresponsive tunnel
            with _lock:
                _status["tunnel"] = "🔴 Failed/No Traffic"
            log("tunnel", f"Tunnel failed verification. Retry 15s…")
            time.sleep(15)


# ═══════════════════════════════════════════════════════════════════
#  OPENALGO HEALTH
# ═══════════════════════════════════════════════════════════════════
def openalgo_health_checker():
    import urllib.request
    while not _shutdown_flag.is_set():
        try:
            # Increased timeout to 8s for remote lag stability
            with urllib.request.urlopen("http://127.0.0.1:5001/", timeout=8) as r:
                with _lock:
                    _status["openalgo"] = (
                        "🟢 Online :5001" if r.status == 200
                        else f"🟡 HTTP {r.status}"
                    )
        except Exception:
            with _lock:
                _status["openalgo"] = "🔴 Offline"
        time.sleep(30)


# ═══════════════════════════════════════════════════════════════════
#  NEXUS AGENT (GPT-4o-mini, tool-calling)
# ═══════════════════════════════════════════════════════════════════
def load_agent():
    global _agent_mod
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("nexus_agent", str(AGENT_FILE))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _agent_mod = mod
        log("agent", "✅ NEXUS Agent online (GPT-4o-mini)")
    except Exception as e:
        log("agent", f"❌ Agent load failed: {e}")


def agent_worker():
    global _agent_thinking
    load_agent()
    while not _shutdown_flag.is_set():
        try:
            msg = _agent_input_q.get(timeout=1)
        except queue.Empty:
            continue
        if not _agent_mod:
            log("agent", "❌ Agent not loaded. Check nexus_agent.py.")
            continue
        with _lock:
            _agent_thinking = True
        log("agent", f"[YOU] {msg}")

        # ── Shorthand Command Interceptor ────────────────────────
        cmd = msg.strip().lower()
        if cmd.startswith("/") or cmd in ["up", "dn", "top", "bot"]:
            processed = False
            parts = cmd.lstrip("/").split()
            base  = parts[0]
            target = parts[1] if len(parts) > 1 else "researcher"
            if target.startswith("r"): target = "researcher"
            if target.startswith("e"): target = "executor"
            if target.startswith("a"): target = "agent"

            if base in ["up", "u"]:
                _offsets[target] = min(MAX_LOG - 10, _offsets[target] + 5)
                log("agent", f"✅ Scrolled {target} UP (+5)")
                processed = True
            elif base in ["dn", "d"]:
                _offsets[target] = max(0, _offsets[target] - 5)
                log("agent", f"✅ Scrolled {target} DOWN (-5)")
                processed = True
            elif base in ["top", "t"]:
                _offsets[target] = MAX_LOG - PANEL_HEIGHTS[target]
                log("agent", f"✅ Scrolled {target} to TOP")
                processed = True
            elif base in ["bot", "b", "reset"]:
                _offsets[target] = 0
                log("agent", f"✅ Scrolled {target} to BOTTOM")
                processed = True

            if processed:
                with _lock: _agent_thinking = False
                continue

        try:
            reply = _agent_mod.run_agent(msg, _agent_history)
            log("agent", f"[NEXUS] {reply}")
        except Exception as e:
            log("agent", f"❌ Agent error: {e}")
        with _lock:
            _agent_thinking = False


# ═══════════════════════════════════════════════════════════════════
#  COLORED RICH PANELS
# ═══════════════════════════════════════════════════════════════════
def build_header() -> Panel:
    t = ist_now()
    mkt_open = (
        t.weekday() < 5
        and t.replace(hour=9, minute=15) <= t <= t.replace(hour=15, minute=30)
    )
    txt = Text(justify="center")
    # Heartbeat indicator
    hb = "●" if int(time.time()) % 2 == 0 else "○"
    txt.append(f"{hb} ", style="bold green" if hb == "●" else "dim green")
    
    txt.append("⚡ NEXUS COMMAND CENTER v2.2   ", style="bold cyan")
    txt.append(f"  {t.strftime('%A %d %b %Y  %H:%M:%S IST')}   ", style="dim white")
    txt.append(
        "🟢 MARKET OPEN" if mkt_open else "🔴 MARKET CLOSED",
        style="bold green" if mkt_open else "bold red"
    )
    return Panel(txt, style="cyan", padding=(0, 2))


def build_system_panel() -> Panel:
    with _lock:
        st      = dict(_status)
        syslogs = list(_log_lines["system"][-6:])

    table = Table(show_header=False, box=None, padding=(0, 1))
    table.add_column("Svc",    style="bold dim", min_width=10)
    table.add_column("Status", min_width=14)

    for svc, stat in st.items():
        color = "green" if "🟢" in stat else ("yellow" if "🟡" in stat else "red")
        table.add_row(svc.upper(), Text(stat, style=color))

    log_txt = Text()
    for line in syslogs:
        log_txt.append(line + "\n", style="dim")

    return Panel(Group(table, Text(""), log_txt),
                 title="[bold cyan]⚙  SYSTEM[/bold cyan]",
                 box=box.ROUNDED,
                 border_style="cyan", padding=(0, 1))


def build_positions_panel() -> Panel:
    report = read_report()
    table  = Table(box=box.SIMPLE_HEAVY, show_header=True, header_style="bold white")
    table.add_column("Symbol",  style="bold white", min_width=10)
    table.add_column("Dir",     min_width=5)
    table.add_column("Entry",   justify="right", style="white")
    table.add_column("SL",      justify="right", style="red")
    table.add_column("T1",      justify="right", style="green")
    table.add_column("AI",      justify="right", style="yellow")
    table.add_column("R:R",     justify="right", style="cyan")

    buys  = report.get("buy_candidates",  [])[:6]
    sells = report.get("sell_candidates", [])[:3]

    if not buys and not sells:
        table.add_row("[dim]Researcher scanning… signals will appear here[/dim]",
                      "", "", "", "", "", "")
    else:
        for c in buys + sells:
            action = c.get("action", "BUY")
            col    = "bold green" if action == "BUY" else "bold red"
            tgts   = c.get("targets") or {}
            t1     = _safe_float(tgts.get("t1") or c.get("intraday_target") or 0)
            
            score  = _safe_float(c.get('ai_score', 0))
            # Conviction bar calculation
            bar_len = int(score) if score > 0 else 0
            conviction = "█" * bar_len + "░" * (10 - bar_len)
            score_style = "green" if score > 7 else ("yellow" if score > 5 else "red")
            
            table.add_row(
                c.get("symbol", "?"),
                Text(action, style=col),
                f"₹{_safe_float(c.get('current_price', 0)):,.2f}",
                f"₹{_safe_float(c.get('stop_loss_price', 0)):,.2f}",
                f"₹{t1:,.2f}" if t1 else "—",
                Text(f"{score:.1f}\n{conviction}", style=score_style),
                f"{_safe_float(c.get('risk_reward_ratio', 0)):.1f}",
            )

    vix   = report.get("vix", "—")
    mode  = report.get("trading_mode", "—")
    cycle = report.get("cycle", "—")

    # VIX color
    try:
        vix_f = float(str(vix).split()[0])
        vix_col = "green" if vix_f < 18 else ("yellow" if vix_f < 22 else "red")
        vix_str = f"[{vix_col}]VIX:{vix_f:.1f}[/{vix_col}]"
    except Exception:
        vix_str = f"VIX:{vix}"

    return Panel(
        table,
        title=f"[bold green]📈  LIVE SIGNALS[/bold green]  [dim]{vix_str}  Mode:{mode}  Cycle:#{cycle}[/dim]",
        box=box.ROUNDED,
        border_style="green", padding=(0, 1)
    )


def _colour_log_line(line: str) -> tuple[str, str]:
    """Return (text, style) for a single log line."""
    line_l = line.lower()
    if any(x in line for x in ["BUY", "🔥", "✅"]):
        return line, "green"
    elif any(x in line for x in ["SELL", "SHORT", "🩸", "EXIT", "❌"]):
        return line, "bright_red"
    elif any(x in line for x in ["⚠", "WARN", "BEAR", "KILL"]):
        return line, "yellow"
    elif any(x in line for x in ["━━", "═══", "Cycle", "SCAN"]):
        return line, "bold cyan"
    elif any(x in line for x in ["AI Score", "R:R", "Entry:", "T1:", "T2:", "T3:"]):
        return line, "cyan"
    elif any(x in line for x in ["₹", "Charges", "Net@"]):
        return line, "bright_yellow"
    elif any(x in line for x in ["GSPL", "CRISIL", "ZEEL", "NIFTY", "VIX"]):
        return line, "bright_white"
    elif "dim" in line_l or "info" in line_l:
        return line, "dim"
    return line, "white"


def build_researcher_panel() -> Panel:
    with _lock:
        all_lines = list(_log_lines["researcher"])
        off       = _offsets["researcher"]
    
    # Viewport slicing
    h = PANEL_HEIGHTS["researcher"]
    start = max(0, len(all_lines) - h - off)
    end   = len(all_lines) - off
    lines = all_lines[start:end]

    report = read_report()
    txt = Text(overflow="fold")
    for line in lines:
        text, style = _colour_log_line(line)
        txt.append(text + "\n", style=style)

    # Status info in title
    page_info = f" [dim]({len(all_lines)} lines" + (f" | Offset: {off}" if off else "") + ")[/dim]"

    nxt = report.get("next_run_at")
    if nxt:
        try:
            nxt_dt = datetime.fromisoformat(nxt)
            secs = max(0, (nxt_dt - ist_now()).total_seconds())
            m, s = divmod(int(secs), 60)
            txt.append(f"\n⏰ Next scan in {m}m {s}s", style="bold dim cyan")
        except Exception:
            pass

    return Panel(txt,
                 title=f"[bold cyan]🔬  RESEARCHER[/bold cyan]{page_info}",
                 box=box.ROUNDED,
                 border_style="cyan", padding=(0, 1))


def build_executor_panel() -> Panel:
    with _lock:
        all_lines = list(_log_lines["executor"])
        off       = _offsets["executor"]
    
    h = PANEL_HEIGHTS["executor"]
    start = max(0, len(all_lines) - h - off)
    end   = len(all_lines) - off
    lines = all_lines[start:end]

    txt = Text(overflow="fold")
    for line in lines:
        text, style = _colour_log_line(line)
        txt.append(text + "\n", style=style)

    page_info = f" [dim]({len(all_lines)} lines" + (f" | Offset: {off}" if off else "") + ")[/dim]"

    state = read_state()
    daily_pnl = state.get("daily_pnl", 0)
    kills     = state.get("global_kill", False)
    open_cnt  = state.get("open_count", 0)
    col = "green" if daily_pnl >= 0 else "red"
    txt.append(
        f"\n💰 Day P&L: ₹{daily_pnl:+.0f}  |  Open: {open_cnt}"
        + ("  🔴 KILL SWITCH" if kills else ""),
        style=f"bold {col}"
    )

    return Panel(txt,
                 title=f"[bold green]⚡  EXECUTOR[/bold green]{page_info}",
                 box=box.ROUNDED,
                 border_style="green", padding=(0, 1))


def build_agent_panel() -> Panel:
    with _lock:
        all_logs = list(_log_lines["agent"])
        thinking = _agent_thinking
        off      = _offsets["agent"]

    h = PANEL_HEIGHTS["agent"]
    start = max(0, len(all_logs) - h - off)
    end   = len(all_logs) - off
    logs  = all_logs[start:end]

    txt = Text(overflow="fold")
    if not logs:
        txt.append("NEXUS Agent ready\n", style="bold dim magenta")
        txt.append("\nExamples:\n", style="dim")
        for ex in ["buy 5 RELIANCE", "exit all positions",
                   "research TATASTEEL", "show my P&L today",
                   "set SL for GSPL to 262"]:
            txt.append(f"  • {ex}\n", style="dim cyan")
        txt.append("\nType at the prompt below ↓", style="dim magenta")
    else:
        for line in logs:
            if "[YOU]" in line:
                txt.append(line + "\n", style="bold bright_green")
            elif "[NEXUS]" in line:
                txt.append(line + "\n", style="bold bright_cyan")
            elif "✅" in line:
                txt.append(line + "\n", style="green")
            elif "❌" in line or "error" in line.lower():
                txt.append(line + "\n", style="red")
            else:
                txt.append(line + "\n", style="dim")

    if thinking:
        txt.append("\n🤔 NEXUS thinking…", style="bold yellow")

    page_info = f" [dim]({len(all_logs)} msg" + (f" | Offset: {off}" if off else "") + ")[/dim]"
    return Panel(txt,
                 title=f"[bold magenta]🤖  NEXUS AGENT  (⚡ NEXUS → below)[/bold magenta]{page_info}",
                 box=box.ROUNDED,
                 border_style="magenta", padding=(0, 1))


# ═══════════════════════════════════════════════════════════════════
#  LAYOUT
# ═══════════════════════════════════════════════════════════════════
def build_layout() -> Layout:
    layout = Layout()
    layout.split_column(
        Layout(name="header",  size=3),
        Layout(name="top",     ratio=2),
        Layout(name="bottom",  ratio=3),
    )
    layout["top"].split_row(
        Layout(name="system",    ratio=1),
        Layout(name="positions", ratio=3),
    )
    layout["bottom"].split_row(
        Layout(name="research",  ratio=1),
        Layout(name="executor",  ratio=1),
        Layout(name="agent",     ratio=1),
    )
    layout["header"].update(build_header())
    layout["system"].update(build_system_panel())
    layout["positions"].update(build_positions_panel())
    layout["research"].update(build_researcher_panel())
    layout["executor"].update(build_executor_panel())
    layout["agent"].update(build_agent_panel())
    return layout


# ═══════════════════════════════════════════════════════════════════
#  GRACEFUL SHUTDOWN — ask about open positions
# ═══════════════════════════════════════════════════════════════════
def graceful_shutdown(live):
    """Called on Ctrl+C. Exits Live cleanly, asks about positions, kills procs."""
    live.stop()
    kill_all()

    console.print("\n[bold yellow]⏹  NEXUS COMMAND CENTER — Shutdown[/bold yellow]")

    state = read_state()
    open_count = state.get("open_count", 0)
    kills = state.get("global_kill", False)

    if open_count > 0 and not kills:
        console.print(f"\n[bold red]⚠️  You have {open_count} open position(s).[/bold red]")
        try:
            ans = input("Force exit ALL positions now? (y/n) [n]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            ans = "n"

        if ans == "y":
            console.print("[yellow]Sending force-exit to executor…[/yellow]")
            sentinel = BASE_DIR / "nexus_force_exit.flag"
            sentinel.write_text("1")
            time.sleep(3)
            if sentinel.exists():
                sentinel.unlink()
            console.print("[green]Force-exit signal sent.[/green]")
        else:
            console.print("[dim]Positions left open. Manage them in your broker portal.[/dim]")
    elif open_count == 0:
        console.print("[dim]No open positions — clean shutdown.[/dim]")

    console.print("[bold green]✅ NEXUS Command Center stopped.[/bold green]")


# ═══════════════════════════════════════════════════════════════════
#  PRE-LAUNCH MODE SELECTION
# ═══════════════════════════════════════════════════════════════════
def select_researcher_mode() -> tuple:
    """Interactive mode selection BEFORE TUI launches.
    Returns (extra_researcher_args, force_paper_mode)."""
    console.print("\n" + "═" * 58, style="cyan")
    console.print("  [bold cyan]NEXUS SUPER RESEARCHER — Select Scan Mode[/bold cyan]")
    console.print("═" * 58, style="cyan")
    console.print("  [bold green][1][/bold green] 🔴  Live Research   — Real NSE data, full AI analysis")
    console.print("  [bold yellow][2][/bold yellow] 🎲  Simulation      — Synthetic data + auto paper-trade executor")
    console.print("  [bold blue][3][/bold blue] 🌅  Pre-Market      — Global cues + wait for 9:15 AM")
    console.print("═" * 58, style="cyan")
    try:
        choice = input("  Select [1/2/3] (default=1): ").strip() or "1"
    except (EOFError, KeyboardInterrupt):
        choice = "1"

    extra_args: list = []
    force_paper = False

    if choice == "2":
        try:
            secs = input("  Sim cycle interval (seconds) [default=60]: ").strip()
        except (EOFError, KeyboardInterrupt):
            secs = "60"
        secs = secs if secs.isdigit() else "60"
        extra_args  = ["--sim", "--sim-secs", secs]
        force_paper = True
        console.print(f"\n  [yellow]📝 Sim mode — {secs}s cycles | Executor: PAPER TRADE (auto)[/yellow]")
    elif choice == "3":
        extra_args = ["--premarket"]
        console.print("\n  [blue]🌅 Pre-market mode — global cues first[/blue]")
    else:
        extra_args = ["--loop", "30"]
        console.print("\n  [green]📡 Live research — 30-min loop[/green]")

    console.print()
    return extra_args, force_paper


# ═══════════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════════
_researcher_cmd: list = []   # set in main() after mode selection


def main():
    global _researcher_cmd
    archive_old_reports()

    parser = argparse.ArgumentParser(description="NEXUS COMMAND CENTER v2.2")
    parser.add_argument("--paper",         action="store_true", help="Paper trading")
    parser.add_argument("--no-ssh",        action="store_true", help="Skip SSH tunnel")
    parser.add_argument("--research-only", action="store_true", help="Researcher only")
    args = parser.parse_args()

    # ── PRE-LAUNCH: Ask researcher mode (before TUI takes screen) ──
    console.print(Panel.fit(
        "[bold cyan]⚡ NEXUS COMMAND CENTER v2.2[/bold cyan]\n"
        + ("[bold yellow]📝 PAPER TRADING MODE[/bold yellow]\n" if args.paper else "")
        + "[dim]All systems boot. One terminal. AI agent included.[/dim]",
        border_style="cyan", padding=(1, 4)
    ))

    researcher_extra, force_paper = select_researcher_mode()
    _researcher_cmd = RESEARCHER_BASE + researcher_extra

    # NEXUS_COMMAND_MODE=1 suppresses interactive prompts in subprocesses
    # PYTHONUNBUFFERED=1 forces immediate stdout flush through the pipe (critical for TUI)
    base_env: dict[str, str] = {
        "NEXUS_COMMAND_MODE": "1",
        "PYTHONUNBUFFERED": "1",
        "OPENALGO_HOST": "http://127.0.0.1:5001",
        "OPENALGO_BASE": "http://127.0.0.1:5001/api/v1",
    }

    # Sim mode forces paper trading on the executor (no real orders, no market-hours gate)
    if args.paper or force_paper:
        base_env["PAPER_TRADING"] = "true"
        if force_paper and not args.paper:
            console.print("  [yellow]⚡ Auto-enabling PAPER TRADING for executor (sim mode)[/yellow]\n")

    # ── SSH TUNNEL ──────────────────────────────────────────────────
    if not args.no_ssh and not args.paper:
        threading.Thread(target=ssh_tunnel_manager, daemon=True).start()
        log("system", "SSH tunnel manager started")
        time.sleep(3)
    else:
        with _lock:
            _status["tunnel"] = "🟡 Skipped"
        log("system", "SSH tunnel skipped (--no-ssh or paper mode)")

    # ── OPENALGO HEALTH ─────────────────────────────────────────────
    threading.Thread(target=openalgo_health_checker, daemon=True).start()

    # ── RESEARCHER ──────────────────────────────────────────────────
    rproc = start_process("researcher", _researcher_cmd, env=base_env)
    with _lock:
        _status["researcher"] = "🟢 Running"
    log("system", f"Researcher started (pid={rproc.pid})")

    # ── EXECUTOR ────────────────────────────────────────────────────
    if not args.research_only:
        time.sleep(4)
        eproc = start_process("executor", EXECUTOR_CMD, env=base_env)
        with _lock:
            _status["executor"] = "🟢 Running"
        log("system", f"Executor started (pid={eproc.pid})")
    else:
        with _lock:
            _status["executor"] = "🟡 Skipped (research-only)"

    # ── AGENT WORKER ────────────────────────────────────────────────
    threading.Thread(target=agent_worker, daemon=True).start()

    # ── PROCESS WATCHER ─────────────────────────────────────────────
    threading.Thread(target=process_watcher, args=(args, base_env), daemon=True).start()

    log("system", "✅ All systems GO — TUI active. Type ⚡ NEXUS → to chat.")

    # ── AGENT INPUT LOOP ────────────────────────────────────────────
    # Runs in a daemon thread. Uses input() which works fine when screen=False.
    def _agent_input_loop():
        time.sleep(4)
        while not _shutdown_flag.is_set():
            try:
                user_input = input("\n⚡ NEXUS → ").strip()
                if user_input and not _shutdown_flag.is_set():
                    _agent_input_q.put(user_input)
            except (EOFError, KeyboardInterrupt):
                break
            except Exception:
                time.sleep(1)

    threading.Thread(target=_agent_input_loop, daemon=True).start()

    # ── RICH LIVE TUI ───────────────────────────────────────────────
    # screen=False so input() is visible at the bottom of the terminal.
    # The layout refreshes every second above the cursor line.
    live = Live(console=console, screen=False,
                refresh_per_second=1, transient=False)

    try:
        live.start()
        while True:
            live.update(build_layout())
            time.sleep(1)

    except KeyboardInterrupt:
        graceful_shutdown(live)
        sys.exit(0)

    except Exception as e:
        if live: live.stop()
        kill_all()
        import traceback
        error_msg = traceback.format_exc()
        console.print(f"[bold red]Fatal error: {e}[/bold red]")
        with open("nexus_fatal.log", "a") as f:
            f.write(f"\n[{datetime.now()}] FATAL CRASH\n{error_msg}\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
