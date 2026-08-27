#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════════╗
║       NEXUS MISSION CONTROL  ·  LIVE TUI  ·  READ-ONLY          ║
╚══════════════════════════════════════════════════════════════════╝
  python3 nexus_monitor.py
  q/Ctrl+C = quit
"""

import os, json, time, sys, shutil, threading, re, subprocess
from datetime import datetime, timezone, timedelta
from pathlib import Path

# ── ANSI ─────────────────────────────────────────────────────────────────────
NC  = "\033[0m"
BLD = "\033[1m"
DIM = "\033[2m"
UL  = "\033[4m"
INV = "\033[7m"

def fg(n):   return f"\033[38;5;{n}m"
def bg(n):   return f"\033[48;5;{n}m"

# Named colours
WHITE   = fg(255); GRAY    = fg(245); DGRAY   = fg(238)
CYAN    = fg(51);  LCYAN   = fg(123); DCYAN   = fg(37)
GREEN   = fg(82);  LGREEN  = fg(120); DGREEN  = fg(28)
RED     = fg(196); LRED    = fg(210); DRED    = fg(88)
YELLOW  = fg(226); LYELLOW = fg(229)
MAGENTA = fg(201); LMAG    = fg(219)
ORANGE  = fg(208)
BLUE    = fg(33)

BG_HEADER = bg(17)
BG_PANEL  = bg(235)
BG_ROW    = bg(233)
BG_BUY    = bg(22)
BG_SELL   = bg(52)
BG_WARN   = bg(58)

# ── PATHS ─────────────────────────────────────────────────────────────────────
BASE          = Path(__file__).parent
REPORT_FILE   = BASE / "nutana_alpha_report.json"
STATE_FILE    = BASE / "nexus_state.json"
EXECUTOR_LOG  = BASE / "executor.log"
RESEARCHER_LOG= BASE / "researcher_new.log"
JOURNAL_FILE  = BASE / "nexus_trade_journal.json"
TOKEN_FILE    = BASE / "access_token.txt"

ORACLE_IP     = "140.245.9.0"
REFRESH_SECS  = 3

IST = timezone(timedelta(hours=5, minutes=30))

# ── UTILS ─────────────────────────────────────────────────────────────────────
def ist_now(): return datetime.now(IST)

def strip_ansi(s):
    return re.sub(r'\033\[[^m]*m', '', str(s))

def vlen(s):
    return len(strip_ansi(s))

def safe_json(path: Path):
    try:
        if path.exists() and path.stat().st_size > 4:
            with open(path) as f:
                return json.load(f)
    except Exception:
        pass
    return {} if True else []

def tail_log(path: Path, n: int = 10):
    try:
        if not path.exists(): return []
        with open(path, errors="replace") as f:
            lines = f.readlines()
        return [l.rstrip() for l in lines[-n:]]
    except Exception:
        return []

def file_age(path: Path) -> float:
    try:    return time.time() - path.stat().st_mtime
    except: return 9999.0

def age_str(secs: float) -> str:
    if secs < 60:   return f"{GREEN}{int(secs)}s{NC}"
    if secs < 3600: return f"{YELLOW}{int(secs//60)}m{NC}"
    return f"{RED}{int(secs//3600)}h{NC}"

def pnl_str(val: float) -> str:
    val = float(val)
    if val > 0:  return f"{BLD}{GREEN}+₹{val:.2f}{NC}"
    if val < 0:  return f"{BLD}{RED}-₹{abs(val):.2f}{NC}"
    return f"{DGRAY}₹0.00{NC}"

def score_bar(score: float, width: int = 12) -> str:
    score = float(score)
    filled = max(0, min(width, int((score / 10.0) * width)))
    bar = "█" * filled + "░" * (width - filled)
    c = GREEN if score >= 7 else YELLOW if score >= 5 else RED
    return f"{c}{bar}{NC} {BLD}{score:.1f}{NC}"

def tw() -> int:
    return shutil.get_terminal_size((130, 40)).columns

def pad_to(s: str, width: int) -> str:
    visible = vlen(s)
    if visible >= width:
        return s
    return s + " " * (width - visible)

def rpad(s: str, width: int) -> str:
    visible = vlen(s)
    if visible >= width:
        return s
    return " " * (width - visible) + s

def clear():
    sys.stdout.write("\033[2J\033[H")
    sys.stdout.flush()

# ── SHARED STATE (ping runs in background thread) ─────────────────────────────
_oracle_status = {"up": None, "checked": 0.0}

def _ping_oracle():
    while True:
        try:
            r = subprocess.run(
                ["ping", "-c", "1", "-W", "2", ORACLE_IP],
                capture_output=True, timeout=4
            )
            _oracle_status["up"] = (r.returncode == 0)
        except Exception:
            _oracle_status["up"] = False
        _oracle_status["checked"] = time.time()
        time.sleep(30)

# ── RENDER SECTIONS ───────────────────────────────────────────────────────────

def section_header(title: str) -> str:
    w = tw()
    bar = "─" * (w - 4)
    return f"{DCYAN}╔══{NC} {BLD}{CYAN}{title}{NC} {DCYAN}{'═'*max(0, w-4-len(title)-2)}╗{NC}"

def section_footer() -> str:
    return f"{DCYAN}╚{'═'*(tw()-2)}╝{NC}"

def render_topbar() -> list:
    w    = tw()
    now  = ist_now()
    time_str = now.strftime("%H:%M:%S IST")
    date_str = now.strftime("%a %d %b %Y")

    # Market status
    mkt_open  = now.weekday() < 5 and (9, 15) <= (now.hour, now.minute) < (15, 30)
    mkt_color = GREEN if mkt_open else RED
    mkt_label = "MARKET OPEN" if mkt_open else "MARKET CLOSED"

    # Time to open/close
    if mkt_open:
        close_t = now.replace(hour=15, minute=10, second=0, microsecond=0)
        delta   = int((close_t - now).total_seconds())
        clock   = f"{YELLOW}Force-exit in {delta//60}m {delta%60}s{NC}"
    elif now.weekday() < 5 and now.hour < 9:
        open_t  = now.replace(hour=9, minute=15, second=0, microsecond=0)
        delta   = int((open_t - now).total_seconds())
        clock   = f"{CYAN}Opens in {delta//60}m {delta%60}s{NC}"
    else:
        clock   = f"{DGRAY}Next session: Tomorrow 9:15 AM{NC}"

    title = f"{BLD}{MAGENTA}  NEXUS MISSION CONTROL{NC}"
    right = f"{mkt_color}{BLD}{mkt_label}{NC}  {GRAY}{date_str}  {WHITE}{BLD}{time_str}{NC}"

    pad = w - vlen(title) - vlen(right) - 2
    lines = []
    lines.append(f"{BG_HEADER}{BLD}{MAGENTA}{'═'*w}{NC}")
    lines.append(f"{BG_HEADER}{title}{' '*max(1,pad)}{right}  {NC}")
    lines.append(f"{BG_HEADER}  {clock}{' '*(w - vlen(clock) - 4)}{DIM}q=quit  r=refresh{NC}")
    lines.append(f"{BLD}{MAGENTA}{'═'*w}{NC}")
    return lines

def render_system_health(state: dict) -> list:
    w = tw()
    lines = [f"\n{section_header('SYSTEM HEALTH')}"]

    # Executor
    exec_age  = file_age(STATE_FILE)
    exec_ok   = exec_age < 30
    exec_icon = f"{GREEN}●{NC}" if exec_ok else f"{RED}●{NC}"
    exec_lbl  = f"{GREEN}ALIVE{NC}" if exec_ok else f"{RED}STALE{NC}"

    # Researcher
    rpt_age   = file_age(REPORT_FILE)
    rpt_ok    = rpt_age < 3600
    rpt_icon  = f"{GREEN}●{NC}" if rpt_ok else f"{YELLOW}●{NC}"
    rpt_lbl   = f"{GREEN}FRESH{NC}" if rpt_ok else f"{YELLOW}STALE{NC}"

    # Oracle
    oracle_up = _oracle_status.get("up")
    if oracle_up is None:
        o_icon, o_lbl = f"{YELLOW}●{NC}", f"{YELLOW}CHECKING…{NC}"
    elif oracle_up:
        o_icon, o_lbl = f"{GREEN}●{NC}", f"{GREEN}REACHABLE{NC}"
    else:
        o_icon, o_lbl = f"{RED}●{NC}", f"{RED}OFFLINE{NC}"

    # Token
    tok_ok = TOKEN_FILE.exists() and TOKEN_FILE.stat().st_size > 100
    t_icon = f"{GREEN}●{NC}" if tok_ok else f"{RED}●{NC}"
    t_lbl  = f"{GREEN}VALID{NC}" if tok_ok else f"{RED}MISSING{NC}"

    # Daily PnL progress bar toward ₹400
    dpnl    = float(state.get("daily_pnl", 0))
    target  = 400.0
    pct_done= min(100, max(0, (dpnl / target) * 100))
    bar_w   = 20
    filled  = int(pct_done / 100 * bar_w)
    bar     = f"{GREEN}{'█'*filled}{DGRAY}{'░'*(bar_w-filled)}{NC}"
    goal_str= f"  {BLD}{WHITE}Target ₹400:{NC} {bar} {pnl_str(dpnl)}{DGRAY}/{pnl_str(target)}{NC}  {YELLOW}{pct_done:.0f}%{NC}"

    col_w = (w - 4) // 4
    row = (
        f"  {exec_icon} {BLD}EXECUTOR{NC} {exec_lbl}  {age_str(exec_age):<6}"
        f"  {rpt_icon} {BLD}RESEARCHER{NC} {rpt_lbl}  {age_str(rpt_age):<6}"
        f"  {o_icon} {BLD}ORACLE {DGRAY}({ORACLE_IP}){NC} {o_lbl}"
        f"  {t_icon} {BLD}TOKEN{NC} {t_lbl}"
    )
    lines.append(row)
    lines.append(goal_str)
    lines.append(section_footer())
    return lines

def render_executor(state: dict) -> list:
    lines = [f"\n{section_header('EXECUTOR  ·  LIVE POSITIONS')}"]

    margin   = float(state.get("available_margin", 0))
    dpnl     = float(state.get("daily_pnl", 0))
    open_cnt = int(state.get("open_count", 0))
    killed   = state.get("global_kill", False)
    trades_n = len(state.get("executed_symbols", []))

    row = (
        f"  {BLD}Margin:{NC} {WHITE}₹{margin:,.2f}{NC}"
        f"  {BLD}Day P&L:{NC} {pnl_str(dpnl)}"
        f"  {BLD}Open:{NC} {WHITE}{open_cnt}{NC}"
        f"  {BLD}Traded today:{NC} {WHITE}{trades_n}{NC}"
    )
    if killed:
        row += f"  {BLD}{RED}🔴 GLOBAL KILL{NC}"
    lines.append(row)

    positions = state.get("positions", {})
    if positions:
        hdr = (
            f"  {DIM}{'SYM':<8}{'DIR':<6}{'QTY':>5}  {'ENTRY':>8}  "
            f"{'SL':>8}  {'T1':>8}  {'PEAK':>8}  {'AI':>5}  {'BE?':<4}  P&L{NC}"
        )
        lines.append(hdr)
        lines.append(f"  {DCYAN}{'─'*(tw()-4)}{NC}")
        for sym, pos in positions.items():
            d     = pos.get("direction", "BUY")
            dc    = GREEN if d == "BUY" else RED
            qty   = int(pos.get("qty", 0))
            entry = float(pos.get("entry_price", 0))
            sl    = float(pos.get("stop_loss", 0))
            t1    = float(pos.get("t1", 0))
            peak  = float(pos.get("peak_price", entry))
            ai    = float(pos.get("ai_score", 0))
            pnl   = float(pos.get("pnl", 0))
            be    = "✓" if pos.get("t1_hit") else "·"
            be_c  = GREEN if pos.get("t1_hit") else DGRAY
            lines.append(
                f"  {BLD}{YELLOW}{sym:<8}{NC}"
                f"{dc}{BLD}{d:<6}{NC}"
                f"{WHITE}{qty:>5}{NC}"
                f"  {GRAY}{entry:>8.2f}{NC}"
                f"  {RED}{sl:>8.2f}{NC}"
                f"  {GREEN}{t1:>8.2f}{NC}"
                f"  {CYAN}{peak:>8.2f}{NC}"
                f"  {score_bar(ai, 5)}"
                f"  {be_c}{be:<4}{NC}"
                f"  {pnl_str(pnl)}"
            )
    else:
        lines.append(f"  {DIM}No open positions.{NC}")

    # Executed today
    ex_syms = state.get("executed_symbols", [])
    if ex_syms:
        lines.append(f"\n  {DIM}Traded today: {DGRAY}{' · '.join(ex_syms)}{NC}")

    lines.append(section_footer())
    return lines

def render_researcher(report: dict) -> list:
    lines = [f"\n{section_header('RESEARCHER  ·  SIGNAL INTELLIGENCE')}"]

    if not isinstance(report, dict) or not report:
        lines.append(f"  {DIM}No report data yet.{NC}")
        lines.append(section_footer())
        return lines

    vix    = report.get("vix", "N/A")
    mode   = report.get("trading_mode", "N/A")
    regime = report.get("market_regime", "DETECTION")
    uid    = str(report.get("uuid", ""))[:8]
    cycle  = report.get("cycle", "?")

    vix_f  = float(vix) if str(vix).replace(".","").isdigit() else 0
    vix_c  = RED if vix_f >= 20 else YELLOW if vix_f >= 15 else GREEN

    lines.append(
        f"  {BLD}VIX:{NC} {vix_c}{BLD}{vix}{NC}"
        f"  {BLD}Mode:{NC} {WHITE}{mode}{NC}"
        f"  {BLD}Regime:{NC} {MAGENTA}{regime}{NC}"
        f"  {BLD}Cycle:{NC} {WHITE}#{cycle}{NC}"
        f"  {BLD}Updated:{NC} {age_str(file_age(REPORT_FILE))}"
        f"  {DIM}uuid:{uid}…{NC}"
    )

    buys  = report.get("buy_candidates", [])
    sells = report.get("sell_candidates", [])
    watch = report.get("watch_list", [])

    # ── BUY SIGNALS ──
    if buys:
        lines.append(f"\n  {BG_BUY}{BLD}{GREEN} ▲ BUY SIGNALS  ({len(buys)}) {NC}")
        lines.append(
            f"  {DIM}{'#':<3} {'SYM':<12} {'AI SCORE':<16} {'PRICE':>8}  "
            f"{'SL':>8}  {'T1':>8}  {'T2':>8}  {'R:R':>5}  {'CONF':>6}  SIGS{NC}"
        )
        lines.append(f"  {DCYAN}{'─'*(tw()-4)}{NC}")
        for i, c in enumerate(buys[:6], 1):
            sym   = str(c.get("symbol","?"))[:11]
            score = float(c.get("ai_score", 0))
            price = float(c.get("current_price", c.get("price", 0)))
            sl    = float(c.get("stop_loss", 0))
            t1    = float(c.get("t1", 0))
            t2    = float(c.get("t2", t1))
            rr    = float(c.get("risk_reward", c.get("rr", 0)))
            conf  = c.get("confidence", c.get("confidence_pct", "?"))
            sigs  = int(c.get("signals_count", c.get("num_signals", 0)))
            rr_c  = GREEN if rr >= 1.5 else YELLOW if rr >= 1.0 else RED
            lines.append(
                f"  {BLD}{WHITE}{i:<3}{NC}"
                f"{BLD}{YELLOW}{sym:<12}{NC}"
                f"{score_bar(score, 12)}"
                f"  {WHITE}{price:>8.2f}{NC}"
                f"  {RED}{sl:>8.2f}{NC}"
                f"  {GREEN}{t1:>8.2f}{NC}"
                f"  {LCYAN}{t2:>8.2f}{NC}"
                f"  {rr_c}{rr:>5.1f}{NC}"
                f"  {GRAY}{conf!s:>5}%{NC}"
                f"  {YELLOW}{sigs:>3}{NC}"
            )

    # ── SELL SIGNALS ──
    if sells:
        lines.append(f"\n  {BG_SELL}{BLD}{RED} ▼ SELL/SHORT SIGNALS  ({len(sells)}) {NC}")
        for i, c in enumerate(sells[:3], 1):
            sym   = str(c.get("symbol","?"))[:11]
            score = float(c.get("ai_score", 0))
            price = float(c.get("current_price", c.get("price", 0)))
            sl    = float(c.get("stop_loss", 0))
            lines.append(
                f"  {BLD}{WHITE}{i:<3}{LRED}{sym:<12}{NC}"
                f"{score_bar(score, 12)}"
                f"  {WHITE}{price:>8.2f}{NC}"
                f"  {GREEN}{sl:>8.2f}{NC}  {RED}SHORT{NC}"
            )

    # ── WATCH HEATMAP ──
    if watch:
        lines.append(f"\n  {DIM}👁  WATCH ({len(watch)}) — ranked by AI:{NC}")
        row = "  "
        for c in watch[:15]:
            sym   = str(c.get("symbol","?"))[:10]
            score = float(c.get("ai_score", 0))
            sc    = GREEN if score >= 7 else YELLOW if score >= 6 else DGRAY
            chip  = f"{BG_PANEL}{sc}{sym}{NC}{DIM}({score:.1f}){NC} "
            row  += chip
        lines.append(row)

    lines.append(section_footer())
    return lines

def render_log_panel(path: Path, label: str, n: int = 7) -> list:
    lines = [f"\n{section_header(f'{label}  ·  TAIL LOG')}"]
    rows = tail_log(path, n)
    if not rows:
        lines.append(f"  {DIM}No data.{NC}")
    for row in rows:
        snippet = row[:tw()-4]
        if any(k in row for k in ("ERROR", "FAILED", "❌", "Traceback")):
            lines.append(f"  {RED}{snippet}{NC}")
        elif any(k in row for k in ("Order Placed", "EXECUTED", "✅", "BUY", "SELL")):
            lines.append(f"  {GREEN}{snippet}{NC}")
        elif any(k in row for k in ("WARNING", "⚠", "SKIPPED")):
            lines.append(f"  {YELLOW}{snippet}{NC}")
        elif any(k in row for k in ("INFO", "ℹ️", "Cycle", "Heartbeat")):
            lines.append(f"  {LCYAN}{snippet}{NC}")
        else:
            lines.append(f"  {DGRAY}{snippet}{NC}")
    lines.append(section_footer())
    return lines

def render_journal(journal) -> list:
    lines = [f"\n{section_header('TRADE JOURNAL  ·  TODAY')}"]
    if not isinstance(journal, list):
        journal = list(journal.values()) if isinstance(journal, dict) else []
    today = ist_now().strftime("%Y-%m-%d")
    today_trades = [t for t in journal if today in str(t.get("entry_time", t.get("timestamp","")))]

    if not today_trades:
        lines.append(f"  {DIM}No trades today.{NC}")
        lines.append(section_footer())
        return lines

    total_pnl = sum(float(t.get("pnl", 0)) for t in today_trades)
    wins  = sum(1 for t in today_trades if float(t.get("pnl",0)) > 0)
    loss  = sum(1 for t in today_trades if float(t.get("pnl",0)) < 0)
    lines.append(
        f"  {BLD}Trades:{NC} {WHITE}{len(today_trades)}{NC}"
        f"  {BLD}W/L:{NC} {GREEN}{wins}{NC}/{RED}{loss}{NC}"
        f"  {BLD}Total P&L:{NC} {pnl_str(total_pnl)}"
    )
    lines.append(
        f"  {DIM}{'SYM':<8} {'DIR':<6} {'QTY':>5}  {'ENTRY':>8}  {'EXIT':>8}  {'P&L':>10}  REASON{NC}"
    )
    lines.append(f"  {DCYAN}{'─'*(tw()-4)}{NC}")
    for t in today_trades[-6:]:
        sym    = str(t.get("symbol","?"))[:7]
        d      = str(t.get("direction","?"))
        dc     = GREEN if d == "BUY" else RED
        qty    = int(t.get("qty", 0))
        entry  = float(t.get("entry_price", 0))
        exitp  = float(t.get("exit_price", 0))
        pnl    = float(t.get("pnl", 0))
        reason = str(t.get("exit_reason", ""))[:28]
        lines.append(
            f"  {BLD}{YELLOW}{sym:<8}{NC}"
            f"{dc}{d:<6}{NC}"
            f"{WHITE}{qty:>5}{NC}"
            f"  {GRAY}{entry:>8.2f}{NC}"
            f"  {GRAY}{exitp:>8.2f}{NC}"
            f"  {pnl_str(pnl):>10}"
            f"  {DIM}{reason}{NC}"
        )
    lines.append(section_footer())
    return lines

def render_footer() -> list:
    w = tw()
    keys = f"{DIM}  q quit   Ctrl+C exit   auto-refresh every {REFRESH_SECS}s{NC}"
    return [f"{BLD}{MAGENTA}{'═'*w}{NC}", keys]

# ── FULL FRAME ────────────────────────────────────────────────────────────────
def render():
    state   = safe_json(STATE_FILE)
    report  = safe_json(REPORT_FILE)
    journal = safe_json(JOURNAL_FILE)
    if not isinstance(journal, list):
        journal = list(journal.values()) if isinstance(journal, dict) else []
    if not isinstance(state,  dict): state  = {}
    if not isinstance(report, dict): report = {}

    clear()
    out = []
    out += render_topbar()
    out += render_system_health(state)
    out += render_executor(state)
    out += render_researcher(report)
    out += render_log_panel(EXECUTOR_LOG,    "EXECUTOR",   n=6)
    out += render_log_panel(RESEARCHER_LOG,  "RESEARCHER", n=5)
    out += render_journal(journal)
    out += render_footer()
    print("\n".join(out), flush=True)

# ── INPUT THREAD ──────────────────────────────────────────────────────────────
_quit = threading.Event()

def _input_thread():
    try:
        import tty, termios, select
        fd  = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        tty.setraw(fd)
        try:
            while not _quit.is_set():
                r, _, _ = select.select([sys.stdin], [], [], 0.2)
                if r:
                    ch = sys.stdin.read(1).lower()
                    if ch in ("q", "\x03", "\x04"):
                        _quit.set(); break
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
    except Exception:
        pass

# ── MAIN ─────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    # Background ping thread
    threading.Thread(target=_ping_oracle, daemon=True).start()
    # Input thread
    threading.Thread(target=_input_thread, daemon=True).start()

    try:
        while not _quit.is_set():
            try:
                render()
            except Exception as e:
                clear()
                print(f"{RED}Render error: {e}{NC}")
            for _ in range(REFRESH_SECS * 10):
                if _quit.is_set(): break
                time.sleep(0.1)
    except KeyboardInterrupt:
        pass
    finally:
        clear()
        print(f"{GREEN}NEXUS Monitor closed.{NC}")
