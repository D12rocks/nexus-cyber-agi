import customtkinter as ctk
import json
import os
import sys
import time
import threading
import subprocess
import socket
import webbrowser
from datetime import datetime, timezone, timedelta

# ═══════════════════════════════════════════════════════════════════════
#  NEXUS ALPHA COMMANDER v5.0 — DESKTOP GUI
#  4-Panel Layout | Live Portfolio | Mobile Server | Subprocess Control
#  Real-time P&L | Trade Cards | Emergency Exit
# ═══════════════════════════════════════════════════════════════════════

STATE_FILE   = "nexus_state.json"
REPORT_FILE  = "nutana_alpha_report.json"
TOKEN_FILE   = "access_token.txt"
MOBILE_PORT  = 5050

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("dark-blue")

# ── Colour palette ──────────────────────────────────────────────────────
GRN   = "#00d084"
RED   = "#ff4757"
YEL   = "#ffd32a"
BLU   = "#0097ff"
BG    = "#080c10"
SURF  = "#0d1117"
BRD   = "#1e2a3a"
TXT   = "#e8ecf0"
DIM   = "#6b7280"
FONT  = ("Consolas", 12)
FONT_B= ("Consolas", 12, "bold")
FONT_L= ("Consolas", 22, "bold")

def ist_now():
    return datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)

def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8",80)); ip = s.getsockname()[0]; s.close()
        return ip
    except: return "127.0.0.1"

# ═══════════════════════════════════════════════════════════════════════
#  PROCESS MANAGER — runs researcher & executor as subprocesses
# ═══════════════════════════════════════════════════════════════════════
class ProcessManager:
    def __init__(self):
        self.researcher_proc = None
        self.executor_proc   = None
        self._lock           = threading.Lock()

    def start_researcher(self, loop_min: int = 0) -> subprocess.Popen:
        with self._lock:
            if self.researcher_proc and self.researcher_proc.poll() is None:
                return self.researcher_proc
            args = [sys.executable, "advanced_researcher.py"]
            if loop_min > 0: args += ["--loop", str(loop_min)]
            p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, bufsize=1)
            self.researcher_proc = p
        return p

    def start_executor(self, mode: int = 1) -> subprocess.Popen:
        with self._lock:
            if self.executor_proc and self.executor_proc.poll() is None:
                return self.executor_proc
            p = subprocess.Popen(
                [sys.executable, "advanced_executor.py", "--mode", str(mode)],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1)
            self.executor_proc = p
        return p

    def stop(self, which: str = "both"):
        with self._lock:
            for attr in (["researcher_proc"] if which=="researcher"
                         else ["executor_proc"] if which=="executor"
                         else ["researcher_proc","executor_proc"]):
                p = getattr(self, attr, None)
                if p and p.poll() is None:
                    p.terminate()

    def is_running(self, which: str) -> bool:
        p = getattr(self, f"{which}_proc", None)
        return p is not None and p.poll() is None

# ═══════════════════════════════════════════════════════════════════════
#  MAIN APP
# ═══════════════════════════════════════════════════════════════════════
class NexusApp(ctk.CTk):

    def __init__(self):
        super().__init__()
        self.title("NEXUS ALPHA COMMANDER v5.0")
        self.geometry("1380x820")
        self.minsize(1100, 700)
        self.configure(fg_color=BG)

        self.pm            = ProcessManager()
        self._state        = {}
        self._running      = True
        self._mode_var     = ctk.IntVar(value=1)   # 0=Manual, 1=Semi, 2=Full
        self._loop_var     = ctk.IntVar(value=30)  # loop interval (min)

        self._build_layout()
        self._start_refresh_loop()

        self.log("🟢 NEXUS ALPHA COMMANDER v5.0 started")
        self.log(f"📱 Mobile dashboard: http://{get_local_ip()}:{MOBILE_PORT}")
        self.log("   → Start executor to activate mobile server")

    # ──────────────────────────────────────────────────────────────────
    #  LAYOUT
    # ──────────────────────────────────────────────────────────────────
    def _build_layout(self):
        self.grid_columnconfigure(0, weight=0, minsize=240)
        self.grid_columnconfigure(1, weight=1)
        self.grid_columnconfigure(2, weight=1)
        self.grid_rowconfigure(0, weight=0, minsize=90)
        self.grid_rowconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=0, minsize=32)

        self._build_header()
        self._build_sidebar()
        self._build_center()
        self._build_console()
        self._build_statusbar()

    # ── Header ─────────────────────────────────────────────────────────
    def _build_header(self):
        hdr = ctk.CTkFrame(self, fg_color=SURF, corner_radius=0)
        hdr.grid(row=0, column=0, columnspan=3, sticky="nsew")
        hdr.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(hdr, text="⚡ NEXUS ALPHA", font=("Consolas",26,"bold"),
                     text_color=GRN).grid(row=0, column=0, padx=20, pady=15, sticky="w")

        # Session P&L strip
        pnl_frame = ctk.CTkFrame(hdr, fg_color="transparent")
        pnl_frame.grid(row=0, column=1, padx=20, sticky="w")

        self.lbl_realized   = self._stat_lbl(pnl_frame, "Realized P&L",  "₹0.00",  0)
        self.lbl_unrealized = self._stat_lbl(pnl_frame, "Unrealized",     "₹0.00",  1)
        self.lbl_trades     = self._stat_lbl(pnl_frame, "Trades",         "0",      2)
        self.lbl_winrate    = self._stat_lbl(pnl_frame, "Win Rate",       "0%",     3)
        self.lbl_capital    = self._stat_lbl(pnl_frame, "Available ₹",    "--",     4)
        self.lbl_positions  = self._stat_lbl(pnl_frame, "Positions",      "0",      5)

        # Time
        self.lbl_time = ctk.CTkLabel(hdr, text="--:--:--", font=("Consolas",14),
                                     text_color=DIM)
        self.lbl_time.grid(row=0, column=2, padx=20, sticky="e")

    def _stat_lbl(self, parent, label, default, col):
        f = ctk.CTkFrame(parent, fg_color=BRD, corner_radius=8)
        f.grid(row=0, column=col, padx=6, pady=8)
        ctk.CTkLabel(f, text=label, font=("Consolas",9), text_color=DIM).pack(padx=10, pady=(5,0))
        v = ctk.CTkLabel(f, text=default, font=("Consolas",14,"bold"), text_color=TXT)
        v.pack(padx=10, pady=(0,5))
        return v

    # ── Sidebar ────────────────────────────────────────────────────────
    def _build_sidebar(self):
        sb = ctk.CTkFrame(self, fg_color=SURF, corner_radius=0, width=240)
        sb.grid(row=1, column=0, sticky="nsew", padx=(0,1))
        sb.grid_propagate(False)

        def section(text):
            ctk.CTkLabel(sb, text=text, font=("Consolas",10,"bold"),
                         text_color=DIM).pack(anchor="w", padx=14, pady=(14,4))

        # ── RESEARCH ───
        section("RESEARCH")
        self.btn_research = ctk.CTkButton(sb, text="▶ RUN RESEARCHER",
                                          fg_color=BLU, hover_color="#0077cc",
                                          font=FONT_B, height=36,
                                          command=self._on_run_research)
        self.btn_research.pack(fill="x", padx=10, pady=3)

        loop_row = ctk.CTkFrame(sb, fg_color="transparent")
        loop_row.pack(fill="x", padx=10, pady=2)
        ctk.CTkLabel(loop_row, text="Loop (min):", font=("Consolas",10),
                     text_color=DIM).pack(side="left")
        self.loop_entry = ctk.CTkEntry(loop_row, width=55, font=FONT,
                                       textvariable=ctk.StringVar(value="30"))
        self.loop_entry.pack(side="right")

        self.btn_stop_research = ctk.CTkButton(sb, text="⏹ STOP RESEARCHER",
                                               fg_color=BRD, hover_color="#2a3a4a",
                                               font=FONT, height=30,
                                               command=lambda: self.pm.stop("researcher"))
        self.btn_stop_research.pack(fill="x", padx=10, pady=2)

        # ── EXECUTOR ───
        section("EXECUTOR")

        mode_frame = ctk.CTkFrame(sb, fg_color="transparent")
        mode_frame.pack(fill="x", padx=10, pady=4)
        ctk.CTkLabel(mode_frame, text="Mode:", font=("Consolas",10),
                     text_color=DIM).pack(side="left")
        ctk.CTkSegmentedButton(mode_frame,
                                values=["Manual","Semi","Auto"],
                                variable=self._mode_var,
                                font=("Consolas",10),
                                width=150).pack(side="right")

        self.btn_executor = ctk.CTkButton(sb, text="▶ START EXECUTOR",
                                          fg_color=GRN, hover_color="#00a866",
                                          text_color="black",
                                          font=FONT_B, height=36,
                                          command=self._on_start_executor)
        self.btn_executor.pack(fill="x", padx=10, pady=3)

        self.btn_stop_exec = ctk.CTkButton(sb, text="⏹ STOP EXECUTOR",
                                           fg_color=BRD, hover_color="#2a3a4a",
                                           font=FONT, height=30,
                                           command=lambda: self.pm.stop("executor"))
        self.btn_stop_exec.pack(fill="x", padx=10, pady=2)

        # ── MOBILE ───
        section("MOBILE CONTROL")
        ip  = get_local_ip()
        url = f"http://{ip}:{MOBILE_PORT}"
        self.mobile_url_lbl = ctk.CTkLabel(sb, text=url, font=("Consolas",10),
                                           text_color=BLU, cursor="hand2")
        self.mobile_url_lbl.pack(padx=10, pady=2)
        self.mobile_url_lbl.bind("<Button-1>", lambda e: webbrowser.open(url))

        ctk.CTkButton(sb, text="📱 Open in Browser", fg_color=BRD,
                      hover_color="#2a3a4a", font=FONT, height=30,
                      command=lambda: webbrowser.open(url)).pack(
            fill="x", padx=10, pady=2)

        self.mobile_status = ctk.CTkLabel(sb, text="● Mobile: Offline",
                                          font=("Consolas",10), text_color=RED)
        self.mobile_status.pack(padx=10, pady=2)

        # ── DANGER ZONE ───
        section("DANGER ZONE")
        ctk.CTkButton(sb, text="🚨 EMERGENCY EXIT ALL",
                      fg_color="#440000", hover_color=RED,
                      text_color=RED, font=FONT_B, height=40,
                      command=self._on_emergency_exit).pack(fill="x", padx=10, pady=3)

        ctk.CTkButton(sb, text="🔄 RESCAN NOW",
                      fg_color="#1a2f1a", hover_color="#2a4a2a",
                      text_color=GRN, font=FONT, height=32,
                      command=self._on_rescan).pack(fill="x", padx=10, pady=2)

        # ── PROCESS STATUS ───
        section("STATUS")
        self.lbl_res_status = ctk.CTkLabel(sb, text="● Researcher: idle",
                                           font=("Consolas",10), text_color=DIM)
        self.lbl_res_status.pack(anchor="w", padx=14, pady=1)
        self.lbl_exec_status = ctk.CTkLabel(sb, text="● Executor: idle",
                                            font=("Consolas",10), text_color=DIM)
        self.lbl_exec_status.pack(anchor="w", padx=14, pady=1)
        self.lbl_regime = ctk.CTkLabel(sb, text="Market: --",
                                       font=("Consolas",10), text_color=DIM)
        self.lbl_regime.pack(anchor="w", padx=14, pady=1)

    # ── Center (tabbed: Candidates | Positions) ─────────────────────────
    def _build_center(self):
        self.center = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.center.grid(row=1, column=1, sticky="nsew", padx=1)
        self.center.grid_rowconfigure(1, weight=1)
        self.center.grid_columnconfigure(0, weight=1)

        # Tab bar
        tabs = ctk.CTkFrame(self.center, fg_color=SURF, corner_radius=0, height=38)
        tabs.grid(row=0, column=0, sticky="ew")

        self.tab_var = ctk.StringVar(value="candidates")
        ctk.CTkSegmentedButton(tabs,
                                values=["Candidates","Positions"],
                                variable=self.tab_var,
                                font=("Consolas",11,"bold"),
                                command=self._on_tab_change).pack(
            side="left", padx=10, pady=4)

        self.lbl_candidates_count = ctk.CTkLabel(tabs, text="", font=("Consolas",10),
                                                  text_color=YEL)
        self.lbl_candidates_count.pack(side="left", padx=4)

        ctk.CTkButton(tabs, text="⟳ RELOAD REPORT", fg_color=BRD,
                      hover_color="#2a3a4a", font=("Consolas",10), height=26, width=130,
                      command=self._load_report).pack(side="right", padx=10, pady=6)

        # Scrollable trade-card area
        self.scroll_candidates = ctk.CTkScrollableFrame(
            self.center, fg_color=BG, corner_radius=0)
        self.scroll_candidates.grid(row=1, column=0, sticky="nsew")

        self.scroll_positions = ctk.CTkScrollableFrame(
            self.center, fg_color=BG, corner_radius=0)
        self.scroll_positions.grid(row=1, column=0, sticky="nsew")
        self.scroll_positions.grid_remove()

        # placeholder
        self.lbl_no_data = ctk.CTkLabel(
            self.scroll_candidates,
            text="No research report loaded.\nRun researcher first.",
            font=("Consolas",13), text_color=DIM)
        self.lbl_no_data.pack(pady=40)

    # ── Console (right panel) ──────────────────────────────────────────
    def _build_console(self):
        rp = ctk.CTkFrame(self, fg_color=SURF, corner_radius=0)
        rp.grid(row=1, column=2, sticky="nsew", padx=(1,0))
        rp.grid_rowconfigure(1, weight=1)
        rp.grid_columnconfigure(0, weight=1)

        hdr = ctk.CTkFrame(rp, fg_color=BRD, corner_radius=0, height=34)
        hdr.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(hdr, text="  TERMINAL LOG", font=("Consolas",10,"bold"),
                     text_color=GRN).pack(side="left", pady=6)
        ctk.CTkButton(hdr, text="CLR", fg_color="transparent", hover_color=BRD,
                      font=("Consolas",9), width=36, height=22,
                      command=self._clear_log).pack(side="right", padx=4, pady=4)

        self.console = ctk.CTkTextbox(rp, font=("Consolas",10), fg_color=BG,
                                       text_color=GRN, wrap="word",
                                       scrollbar_button_color=BRD)
        self.console.grid(row=1, column=0, sticky="nsew")
        self.console.configure(state="disabled")

    # ── Status bar ─────────────────────────────────────────────────────
    def _build_statusbar(self):
        sb = ctk.CTkFrame(self, fg_color=BRD, corner_radius=0, height=32)
        sb.grid(row=2, column=0, columnspan=3, sticky="ew")
        self.lbl_status = ctk.CTkLabel(sb, text="Ready.", font=("Consolas",10),
                                       text_color=DIM)
        self.lbl_status.pack(side="left", padx=12)
        self.lbl_ist = ctk.CTkLabel(sb, text="", font=("Consolas",10), text_color=DIM)
        self.lbl_ist.pack(side="right", padx=12)

    # ──────────────────────────────────────────────────────────────────
    #  EVENT HANDLERS
    # ──────────────────────────────────────────────────────────────────
    def _on_run_research(self):
        try:
            loop_val = int(self.loop_entry.get())
        except:
            loop_val = 0
        self.log(f"🔍 Starting researcher (loop={loop_val}min)...")
        p = self.pm.start_researcher(loop_val)
        threading.Thread(target=self._pipe_output, args=(p, "RES"), daemon=True).start()
        self.lbl_res_status.configure(text="● Researcher: running", text_color=GRN)

    def _on_start_executor(self):
        mode = self._mode_var.get()
        mode_names = {0:"Manual", 1:"Semi-Auto", 2:"Full-Auto"}
        self.log(f"🚀 Starting executor (mode={mode_names.get(mode,'?')})...")
        p = self.pm.start_executor(mode)
        threading.Thread(target=self._pipe_output, args=(p, "EXE"), daemon=True).start()
        self.lbl_exec_status.configure(text="● Executor: running", text_color=GRN)
        self.mobile_status.configure(text="● Mobile: Active", text_color=GRN)

    def _on_emergency_exit(self):
        import tkinter.messagebox as mb
        if mb.askyesno("EMERGENCY EXIT", "Exit ALL positions immediately?", icon="warning"):
            import requests as req
            try:
                req.post(f"http://localhost:{MOBILE_PORT}/api/emergency_exit", timeout=3)
                self.log("🚨 Emergency exit sent to executor!")
            except:
                self.log("⚠️ Executor not running. Start it first.")

    def _on_rescan(self):
        import requests as req
        try:
            req.post(f"http://localhost:{MOBILE_PORT}/api/rescan", timeout=3)
            self.log("🔄 Rescan signal sent.")
        except:
            self.log("⚠️ Executor not reachable — start executor first.")

    def _on_tab_change(self, val):
        if val == "Candidates":
            self.scroll_candidates.grid()
            self.scroll_positions.grid_remove()
        else:
            self.scroll_positions.grid()
            self.scroll_candidates.grid_remove()

    def _load_report(self):
        if not os.path.exists(REPORT_FILE):
            self.log("⚠️ No report file found. Run researcher first.")
            return
        try:
            with open(REPORT_FILE) as f: data = json.load(f)
            if isinstance(data, list): candidates = data
            else: candidates = data.get("candidates", [])
            buys = [c for c in candidates if c.get("action") == "BUY"]
            self.log(f"📥 Loaded {len(buys)} BUY candidates from report.")
            self._render_candidates(buys)
        except Exception as e:
            self.log(f"❌ Report load error: {e}")

    def _clear_log(self):
        self.console.configure(state="normal")
        self.console.delete("1.0","end")
        self.console.configure(state="disabled")

    # ──────────────────────────────────────────────────────────────────
    #  RENDER CANDIDATE CARDS
    # ──────────────────────────────────────────────────────────────────
    def _render_candidates(self, candidates):
        for w in self.scroll_candidates.winfo_children():
            w.destroy()

        if not candidates:
            ctk.CTkLabel(self.scroll_candidates,
                         text="No BUY candidates in report.",
                         font=FONT, text_color=DIM).pack(pady=30)
            return

        self.lbl_candidates_count.configure(text=f"({len(candidates)} candidates)")

        for c in candidates:
            self._make_candidate_card(self.scroll_candidates, c)

    def _make_candidate_card(self, parent, c):
        sym   = c.get("symbol","")
        conf  = float(c.get("confidence_score", 0))
        price = c.get("price") or c.get("current_price") or 0
        tgt   = c.get("intraday_target","?")
        sl    = c.get("stop_loss_price","?")
        rr    = c.get("risk_reward_ratio","?")
        sigs  = c.get("signals_aligned","?")
        vol   = c.get("vol_surge", 0)
        st    = c.get("supertrend_dir","?")
        rs    = c.get("relative_strength", 0)
        sector= c.get("sector","")
        thesis= c.get("catalyst") or c.get("analysis","")

        conf_col = GRN if conf >= 0.75 else YEL if conf >= 0.55 else RED
        st_col   = GRN if st == "UP" else RED

        card = ctk.CTkFrame(parent, fg_color=SURF, corner_radius=10)
        card.pack(fill="x", padx=10, pady=5)

        # Header row
        hr = ctk.CTkFrame(card, fg_color="transparent")
        hr.pack(fill="x", padx=12, pady=(10,4))
        ctk.CTkLabel(hr, text=sym, font=("Consolas",15,"bold"), text_color=TXT).pack(side="left")
        ctk.CTkLabel(hr, text=f"ST:{st}", font=("Consolas",10,"bold"),
                     text_color=st_col).pack(side="left", padx=8)
        ctk.CTkLabel(hr, text=f"{conf*100:.0f}%", font=("Consolas",12,"bold"),
                     text_color=conf_col).pack(side="right")
        ctk.CTkLabel(hr, text=sector, font=("Consolas",10),
                     text_color=DIM).pack(side="right", padx=8)

        # Metrics grid
        mg = ctk.CTkFrame(card, fg_color="transparent")
        mg.pack(fill="x", padx=12, pady=4)
        metrics = [("Entry",  f"₹{float(price):.2f}" if price else "--"),
                   ("Target", f"₹{tgt}"              if isinstance(tgt,str) else f"₹{tgt:.2f}"),
                   ("SL",     f"₹{sl}"               if isinstance(sl,str)  else f"₹{sl:.2f}"),
                   ("R:R",    str(rr)),
                   ("Sigs",   f"{sigs}/8"),
                   ("Vol",    f"{vol:.1f}x"),
                   ("RS",     f"{rs:+.1f}%")]
        for i,(lbl,val) in enumerate(metrics):
            f = ctk.CTkFrame(mg, fg_color=BRD, corner_radius=6)
            f.grid(row=0, column=i, padx=3, pady=2)
            ctk.CTkLabel(f, text=lbl, font=("Consolas",8), text_color=DIM).pack(padx=8, pady=(4,0))
            col = GRN if lbl in ("Target","RS") else RED if lbl == "SL" else TXT
            ctk.CTkLabel(f, text=val, font=("Consolas",11,"bold"), text_color=col).pack(padx=8, pady=(0,4))

        # Analysis snippet
        if thesis:
            ctk.CTkLabel(card, text=thesis[:160]+"…" if len(thesis)>160 else thesis,
                         font=("Consolas",10), text_color=DIM,
                         wraplength=460, justify="left").pack(anchor="w", padx=12, pady=(2,6))

        # Action buttons
        br = ctk.CTkFrame(card, fg_color="transparent")
        br.pack(fill="x", padx=12, pady=(0,10))
        ctk.CTkButton(br, text=f"✓ APPROVE {sym}",
                      fg_color=GRN, hover_color="#00a866",
                      text_color="black", font=("Consolas",11,"bold"),
                      height=34, command=lambda s=sym: self._approve_trade(s)).pack(
            side="left", expand=True, fill="x", padx=(0,4))
        ctk.CTkButton(br, text="✕ SKIP",
                      fg_color=BRD, hover_color="#2a3a4a",
                      text_color=RED, font=("Consolas",11), height=34).pack(
            side="right", expand=True, fill="x", padx=(4,0))

    def _approve_trade(self, symbol: str):
        """Send approval to running executor via HTTP."""
        import requests as req
        # First find the trade_id from state
        for trade in self._state.get("pending_trades", []):
            if trade.get("symbol") == symbol:
                tid = trade.get("id","")
                try:
                    req.post(f"http://localhost:{MOBILE_PORT}/api/decide/{tid}",
                             json={"decision":"approve"}, timeout=3)
                    self.log(f"✓ Approved {symbol}")
                    return
                except:
                    pass
        self.log(f"⚠️ {symbol}: executor not reachable or trade not pending.")

    # ──────────────────────────────────────────────────────────────────
    #  RENDER POSITION CARDS
    # ──────────────────────────────────────────────────────────────────
    def _render_positions(self, positions):
        for w in self.scroll_positions.winfo_children():
            w.destroy()

        if not positions:
            ctk.CTkLabel(self.scroll_positions,
                         text="No open positions.", font=FONT, text_color=DIM).pack(pady=30)
            return

        for p in positions:
            self._make_position_card(self.scroll_positions, p)

    def _make_position_card(self, parent, p):
        sym   = p.get("symbol","")
        pnl   = p.get("unrealized_pnl", 0)
        pct   = p.get("pct_change", 0)
        entry = p.get("entry_price", 0)
        ltp   = p.get("current_price", 0)
        sl    = p.get("sl", 0)
        tgt   = p.get("target", 0)
        qty   = p.get("qty", 0)
        prog  = max(0, min(100, p.get("target_progress", 0)))

        pnl_col   = GRN if pnl >= 0 else RED
        brd_color = GRN if pnl >= 0 else RED

        card = ctk.CTkFrame(parent, fg_color=SURF, corner_radius=10,
                             border_width=1, border_color=brd_color)
        card.pack(fill="x", padx=10, pady=5)

        hr = ctk.CTkFrame(card, fg_color="transparent")
        hr.pack(fill="x", padx=12, pady=(10,4))
        ctk.CTkLabel(hr, text=sym, font=("Consolas",15,"bold"), text_color=TXT).pack(side="left")
        ctk.CTkLabel(hr, text=f"Qty:{qty}  Entry:₹{entry:.2f}",
                     font=("Consolas",10), text_color=DIM).pack(side="left", padx=10)
        ctk.CTkLabel(hr, text=f"{'+' if pnl>=0 else ''}₹{pnl:.2f}  ({pct:+.2f}%)",
                     font=("Consolas",13,"bold"), text_color=pnl_col).pack(side="right")

        mg = ctk.CTkFrame(card, fg_color="transparent")
        mg.pack(fill="x", padx=12, pady=4)
        for i,(lbl,val) in enumerate([("LTP",f"₹{ltp:.2f}"),
                                       ("Target",f"₹{tgt:.2f}"),
                                       ("SL",f"₹{sl:.2f}"),
                                       ("Progress",f"{prog:.0f}%")]):
            f = ctk.CTkFrame(mg, fg_color=BRD, corner_radius=6)
            f.grid(row=0, column=i, padx=3)
            ctk.CTkLabel(f, text=lbl, font=("Consolas",8), text_color=DIM).pack(padx=8,pady=(4,0))
            col = GRN if lbl=="Target" else RED if lbl=="SL" else TXT
            ctk.CTkLabel(f, text=val, font=("Consolas",11,"bold"), text_color=col).pack(padx=8,pady=(0,4))

        # Progress bar
        pb_frame = ctk.CTkFrame(card, fg_color=BRD, corner_radius=4, height=6)
        pb_frame.pack(fill="x", padx=12, pady=4)
        if prog > 0:
            fill = ctk.CTkFrame(pb_frame, fg_color=pnl_col, corner_radius=4,
                                 height=6, width=int(4.6 * prog))
            fill.place(x=0,y=0)

        br = ctk.CTkFrame(card, fg_color="transparent")
        br.pack(fill="x", padx=12, pady=(2,10))
        ctk.CTkButton(br, text="+ Add More",
                      fg_color=BRD, hover_color="#2a3a4a",
                      text_color=GRN, font=("Consolas",10), height=30,
                      command=lambda s=sym: self._add_position(s,"same")).pack(
            side="left", expand=True, fill="x", padx=(0,4))
        ctk.CTkButton(br, text="Next Best",
                      fg_color=BRD, hover_color="#2a3a4a",
                      text_color=BLU, font=("Consolas",10), height=30,
                      command=lambda s=sym: self._add_position(s,"new")).pack(
            side="left", expand=True, fill="x", padx=4)
        ctk.CTkButton(br, text="EXIT NOW",
                      fg_color="#440000", hover_color=RED,
                      text_color=RED, font=("Consolas",10,"bold"), height=30,
                      command=lambda s=sym: self._exit_pos(s)).pack(
            side="right", expand=True, fill="x", padx=(4,0))

    def _exit_pos(self, symbol):
        import requests as req
        try:
            req.post(f"http://localhost:{MOBILE_PORT}/api/exit/{symbol}", timeout=3)
            self.log(f"📤 Exit sent for {symbol}")
        except:
            self.log(f"⚠️ Executor not reachable.")

    def _add_position(self, symbol, add_type):
        import requests as req
        try:
            req.post(f"http://localhost:{MOBILE_PORT}/api/add_position",
                     json={"symbol": symbol, "type": add_type}, timeout=3)
            self.log(f"📌 Add-position sent: {symbol} ({add_type})")
        except:
            self.log(f"⚠️ Executor not reachable.")

    # ──────────────────────────────────────────────────────────────────
    #  PROCESS OUTPUT PIPE
    # ──────────────────────────────────────────────────────────────────
    def _pipe_output(self, proc, tag: str):
        """Stream subprocess stdout into the log panel."""
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                import re
                clean = re.sub(r'\[.*?\]', '', line)
                self.after(0, self.log, f"[{tag}] {clean}")
        status = proc.wait()
        self.after(0, self.log, f"[{tag}] Process exited (code {status})")
        if tag == "RES":
            self.after(0, lambda: self.lbl_res_status.configure(
                text="● Researcher: idle", text_color=DIM))
        elif tag == "EXE":
            self.after(0, lambda: self.lbl_exec_status.configure(
                text="● Executor: idle", text_color=DIM))
            self.after(0, lambda: self.mobile_status.configure(
                text="● Mobile: Offline", text_color=RED))

    # ──────────────────────────────────────────────────────────────────
    #  REFRESH LOOP — reads nexus_state.json every 3s
    # ──────────────────────────────────────────────────────────────────
    def _start_refresh_loop(self):
        def loop():
            while self._running:
                self.after(0, self._refresh_state)
                time.sleep(3)
        threading.Thread(target=loop, daemon=True).start()

    def _refresh_state(self):
        # Update clock
        t = ist_now()
        self.lbl_time.configure(text=t.strftime("%H:%M:%S IST"))
        self.lbl_ist.configure(text=t.strftime("IST %H:%M:%S | %d %b %Y"))

        # Check process statuses
        res_run  = self.pm.is_running("researcher")
        exec_run = self.pm.is_running("executor")
        if not res_run:
            self.lbl_res_status.configure(text="● Researcher: idle", text_color=DIM)
        if not exec_run:
            self.lbl_exec_status.configure(text="● Executor: idle", text_color=DIM)
            self.mobile_status.configure(text="● Mobile: Offline", text_color=RED)

        # Load state
        if not os.path.exists(STATE_FILE): return
        try:
            with open(STATE_FILE) as f: state = json.load(f)
            self._state = state
        except: return

        sess = state.get("session", {})
        pos  = state.get("positions", [])
        pend = state.get("pending_trades", [])

        realized = sess.get("realized_pnl", 0)
        unreal   = sum(p.get("unrealized_pnl",0) for p in pos)
        trades   = sess.get("total_trades", 0)
        wins     = sess.get("wins", 0)
        wr       = f"{wins/trades*100:.0f}%" if trades > 0 else "0%"
        cap      = state.get("available_capital", 0)

        def color_val(lbl, val, ref=None):
            col = GRN if (ref if ref is not None else val) >= 0 else RED
            lbl.configure(text=f"₹{val:.2f}" if isinstance(val,float) else str(val),
                          text_color=col if isinstance(val,float) and val != 0 else TXT)

        color_val(self.lbl_realized,  realized)
        color_val(self.lbl_unrealized, unreal)
        self.lbl_trades.configure(text=str(trades))
        self.lbl_winrate.configure(text=wr)
        self.lbl_capital.configure(text=f"₹{cap:.0f}")
        self.lbl_positions.configure(text=str(len(pos)))

        regime = state.get("market_regime","--")
        rc = GRN if "UP" in regime else RED if "DOWN" in regime else YEL
        self.lbl_regime.configure(text=f"Market: {regime}", text_color=rc)

        # Mobile server status
        if exec_run:
            self.mobile_status.configure(
                text=f"● Mobile: http://{get_local_ip()}:{MOBILE_PORT}", text_color=GRN)

        # Tab count badges
        cnt = len(pend) + len([c for c in state.get("pending_trades",[]) if c])
        if pend:
            self.lbl_candidates_count.configure(
                text=f"({len(pend)} pending approval)", text_color=YEL)

        # Render the active tab
        if self.tab_var.get() == "Positions":
            self._render_positions(pos)

    # ──────────────────────────────────────────────────────────────────
    #  LOGGING
    # ──────────────────────────────────────────────────────────────────
    def log(self, text: str):
        self.console.configure(state="normal")
        ts = ist_now().strftime("%H:%M:%S")
        self.console.insert("end", f"[{ts}] {text}\n")
        self.console.see("end")
        self.console.configure(state="disabled")
        self.lbl_status.configure(text=text[:80])

    # ──────────────────────────────────────────────────────────────────
    #  CLEANUP
    # ──────────────────────────────────────────────────────────────────
    def on_close(self):
        self._running = False
        self.pm.stop("both")
        self.destroy()

# ═══════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    app = NexusApp()
    app.protocol("WM_DELETE_WINDOW", app.on_close)
    app.mainloop()
