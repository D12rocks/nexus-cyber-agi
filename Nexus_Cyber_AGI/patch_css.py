with open("frontend/src/index.css", "r") as f:
    css = f.read()

new_css = """
/* Bottom Telemetry Array */
.telemetry-deck {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  position: fixed;
  bottom: 0;
  left: 0;
  width: 100%;
  padding: 0 16px 16px 16px;
  background: linear-gradient(to top, rgba(3,3,5,1) 80%, rgba(3,3,5,0));
  z-index: 100;
  transition: height 0.4s cubic-bezier(0.16, 1, 0.3, 1);
}

.terminal-box {
  padding: 16px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 0.8rem;
  line-height: 1.6;
  color: var(--text-muted);
  overflow-y: auto;
  background: #050508;
  border: 1px solid rgba(0, 240, 255, 0.2);
  box-shadow: inset 0 0 40px rgba(0,0,0,0.8), 0 0 20px rgba(0,240,255,0.05);
  border-radius: 8px;
  position: relative;
}

.terminal-header-bar {
  position: sticky;
  top: -16px;
  background: #050508;
  padding: 12px 0 12px 0;
  border-bottom: 1px solid rgba(255,255,255,0.1);
  margin-bottom: 12px;
  z-index: 10;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.log-entry { 
  margin-bottom: 6px; 
  padding: 4px 8px;
  border-radius: 4px;
  background: rgba(255,255,255,0.01);
  border-left: 2px solid transparent;
}
.log-entry:hover {
  background: rgba(255,255,255,0.03);
}
.log-entry.error { color: var(--magenta-core); border-left-color: var(--magenta-core); background: rgba(255,0,60,0.05); }
.log-entry.warn { color: var(--gold-core); border-left-color: var(--gold-core); }
.log-entry.info { color: var(--text-primary); border-left-color: var(--cyan-core); }
.log-entry.dim { color: var(--text-muted); }

.log-controls {
  display: flex;
  justify-content: center;
  position: absolute;
  top: -30px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 101;
}

.expand-btn {
  background: var(--bg-void);
  border: 1px solid rgba(0, 240, 255, 0.3);
  color: var(--cyan-core);
  padding: 4px 16px;
  border-radius: 12px 12px 0 0;
  border-bottom: none;
  cursor: pointer;
  font-family: 'JetBrains Mono', monospace;
  font-size: 0.7rem;
  letter-spacing: 0.1em;
  transition: all 0.2s;
}
.expand-btn:hover {
  background: rgba(0, 240, 255, 0.1);
  box-shadow: 0 -5px 15px rgba(0,240,255,0.1);
}
"""

css = css.replace("""/* Bottom Telemetry Array */
.telemetry-deck {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  height: 220px;
}

.terminal-box {
  padding: 12px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 0.75rem;
  line-height: 1.5;
  color: var(--text-muted);
  overflow-y: auto;
  background: #020202;
  box-shadow: inset 0 0 30px rgba(0,0,0,1);
}
.log-entry { margin-bottom: 4px; }
.log-entry.error { color: var(--magenta-core); }
.log-entry.warn { color: var(--gold-core); }
.log-entry.info { color: var(--cyan-core); }""", new_css)

with open("frontend/src/index.css", "w") as f:
    f.write(css)

print("CSS updated.")
