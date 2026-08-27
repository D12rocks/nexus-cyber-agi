#!/usr/bin/env python3
"""
AGENTIC LAUNCHER — Runs Super Researcher + Super Executor together as ONE system.

Usage:
    python run_agentic.py                  # Both researcher + executor
    python run_agentic.py --researcher     # Researcher only
    python run_agentic.py --executor       # Executor only

The researcher feeds the executor via nutana_alpha_report.json in real-time.
Both share the same process — no need to run them in separate terminals.
"""
import subprocess
import sys
import os
import signal
import time
import threading
import argparse
from datetime import datetime, timedelta, timezone

try:
    from rich.console import Console
    from rich.panel import Panel
    console = Console()
    RICH = True
except ImportError:
    RICH = False
    class _C:
        def print(self, *a, **kw): print(str(a[0]) if a else "")
        def rule(self, t="", **kw): print(f"\n{'='*60} {t} {'='*60}")
    console = _C()


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PYTHON = sys.executable
RESEARCHER = os.path.join(SCRIPT_DIR, "super_researcher.py")
EXECUTOR   = os.path.join(SCRIPT_DIR, "super_executor.py")

# Processes
researcher_proc = None
executor_proc   = None
running = True


def ist_now():
    return datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)


def run_researcher(loop_min=5):
    """Run researcher as subprocess, piping output to terminal."""
    global researcher_proc
    cmd = [PYTHON, RESEARCHER, "--loop", str(loop_min)]
    researcher_proc = subprocess.Popen(
        cmd, stdout=sys.stdout, stderr=sys.stderr,
        cwd=SCRIPT_DIR, bufsize=1,
    )
    researcher_proc.wait()


def run_executor(mode=1):
    """Run executor as subprocess, piping output to terminal."""
    global executor_proc
    cmd = [PYTHON, EXECUTOR, "--mode", str(mode)]
    executor_proc = subprocess.Popen(
        cmd, stdout=sys.stdout, stderr=sys.stderr,
        stdin=sys.stdin, cwd=SCRIPT_DIR, bufsize=1,
    )
    executor_proc.wait()


def signal_handler(sig, frame):
    """Gracefully terminate both processes."""
    global running
    running = False
    console.print("\n[yellow]Shutting down both researcher and executor...[/yellow]")
    for proc in [researcher_proc, executor_proc]:
        if proc and proc.poll() is None:
            proc.send_signal(signal.SIGINT)
    # Give them 5 seconds to clean up
    time.sleep(3)
    for proc in [researcher_proc, executor_proc]:
        if proc and proc.poll() is None:
            proc.terminate()
    console.print("[green]Both processes terminated.[/green]")
    sys.exit(0)


def main():
    parser = argparse.ArgumentParser(description="AGENTIC LAUNCHER — Researcher + Executor")
    parser.add_argument("--researcher", action="store_true", help="Run researcher only")
    parser.add_argument("--executor", action="store_true", help="Run executor only")
    parser.add_argument("--loop", type=int, default=5, help="Researcher loop interval in minutes (default 5)")
    parser.add_argument("--mode", type=int, default=1, help="Executor mode: 0=Manual, 1=Semi-Auto, 2=Full-Auto")
    parser.add_argument("--delay", type=int, default=30,
                        help="Seconds to delay executor start (let researcher produce first report)")
    args = parser.parse_args()

    signal.signal(signal.SIGINT, signal_handler)

    if RICH:
        console.print(Panel.fit(
            "[bold cyan]AGENTIC TRADING SYSTEM[/bold cyan]\n"
            "[dim]Super Researcher + Super Executor running as ONE system[/dim]\n"
            "[dim]Researcher feeds executor via nutana_alpha_report.json[/dim]\n"
            "[dim]News sentinel + momentum scanner + smart exits — all automatic[/dim]\n"
            f"[dim]Researcher loop: {args.loop} min | Executor mode: {args.mode}[/dim]\n"
            "[dim]Ctrl+C to stop both[/dim]",
            border_style="cyan", padding=(1, 4)
        ))

    if args.researcher and not args.executor:
        console.print("[bold green]Starting RESEARCHER only...[/bold green]")
        run_researcher(args.loop)
        return

    if args.executor and not args.researcher:
        console.print("[bold green]Starting EXECUTOR only...[/bold green]")
        run_executor(args.mode)
        return

    # ── RUN BOTH ──
    console.print(f"[bold green]Starting RESEARCHER (loop={args.loop}m)...[/bold green]")
    researcher_thread = threading.Thread(target=run_researcher, args=(args.loop,), daemon=True)
    researcher_thread.start()

    # Wait for first report
    report_path = os.path.join(SCRIPT_DIR, "nutana_alpha_report.json")
    console.print(f"[dim]⏳ Waiting {args.delay}s for researcher to produce first report...[/dim]")

    waited = 0
    while waited < args.delay and running:
        if os.path.exists(report_path):
            mtime = os.path.getmtime(report_path)
            if time.time() - mtime < 60:  # report is fresh
                console.print("[green]✅ Fresh report detected! Starting executor...[/green]")
                break
        time.sleep(5)
        waited += 5

    if not running:
        return

    console.print(f"\n[bold green]Starting EXECUTOR (mode={args.mode})...[/bold green]")
    run_executor(args.mode)


if __name__ == "__main__":
    main()
