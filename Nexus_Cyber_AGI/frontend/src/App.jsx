import { useState, useEffect, useRef } from 'react'
import { motion, AnimatePresence } from 'framer-motion'

const stripAnsi = (str) => typeof str === 'string' ? str.replace(/[\u001b\u009b][[()#;?]*(?:[0-9]{1,4}(?:;[0-9]{0,4})*)?[0-9A-ORZcf-nqry=><]/g, '') : str;

function AnimatedNumber({ value, prefix = "", suffix = "" }) {
  return (
    <motion.span
      key={value}
      initial={{ opacity: 0, scale: 0.9 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ type: "spring", stiffness: 400, damping: 15 }}
    >
      {prefix}{value}{suffix}
    </motion.span>
  );
}

function Loader({ onComplete }) {
  const [progress, setProgress] = useState(0)

  useEffect(() => {
    let current = 0
    const interval = setInterval(() => {
      current += Math.floor(Math.random() * 20) + 5
      if (current >= 100) {
        current = 100
        clearInterval(interval)
        setTimeout(() => onComplete(), 400)
      }
      setProgress(current)
    }, 80)
    return () => clearInterval(interval)
  }, [onComplete])

  return (
    <motion.div 
      className="loader-screen"
      style={{ position: 'fixed', top: 0, left: 0, width: '100vw', height: '100vh', background: 'var(--bg-void)', zIndex: 10000, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center' }}
      initial={{ opacity: 1 }}
      exit={{ opacity: 0, filter: 'blur(20px)', scale: 1.1 }}
      transition={{ duration: 0.6, ease: [0.76, 0, 0.24, 1] }}
    >
      <div style={{ fontFamily: 'Chakra Petch', fontSize: '3rem', fontWeight: 700, color: 'var(--cyan-core)', textShadow: 'var(--cyan-glow)' }}>
        <span className="glitch-text" data-text="INITIALIZING AGI CORE">INITIALIZING AGI CORE</span>
      </div>
      <div style={{ marginTop: 20, width: '300px', height: '2px', background: 'rgba(0,240,255,0.2)', position: 'relative' }}>
        <motion.div 
          style={{ position: 'absolute', top: 0, left: 0, height: '100%', background: 'var(--cyan-core)', boxShadow: 'var(--cyan-glow)' }}
          animate={{ width: `${progress}%` }}
          transition={{ ease: "easeOut" }}
        />
      </div>
      <div style={{ marginTop: 10, fontFamily: 'JetBrains Mono', color: 'var(--cyan-core)' }}>{progress}%</div>
    </motion.div>
  )
}

function App() {
  const [loading, setLoading] = useState(true)
  
  const [state, setState] = useState({ 
    status: 'INITIALIZING', trades_today: 0, daily_pnl: 0, 
    kill_switch_active: false, open_positions: {}, closed_positions: [], live_signals: [], logs: { researcher: [], executor: [] }
  })

  const ws = useRef(null)
  const researcherLogRef = useRef(null)
  const executorLogRef = useRef(null)

  useEffect(() => {
    if (researcherLogRef.current) researcherLogRef.current.scrollTop = researcherLogRef.current.scrollHeight
    if (executorLogRef.current) executorLogRef.current.scrollTop = executorLogRef.current.scrollHeight
  }, [state.logs])

  const getBaseUrl = () => {
    if (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1') {
      return 'http://localhost:8010';
    }
    return window.location.origin;
  };

  const getWsUrl = () => {
    if (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1') {
      return 'ws://localhost:8010/ws';
    }
    return window.location.protocol === 'https:' ? `wss://${window.location.host}/ws` : `ws://${window.location.host}/ws`;
  };

  useEffect(() => {
    fetch(`${getBaseUrl()}/api/state`)
      .then(r => r.json())
      .then(d => setState(prev => ({...prev, ...d})))
      .catch(() => {})

    ws.current = new WebSocket(getWsUrl())
    ws.current.onmessage = (event) => {
      const data = JSON.parse(event.data)
      setState(prevState => ({ ...prevState, ...data }))
    }
    return () => { if(ws.current) ws.current.close() }
  }, [])

  const sendCommand = async (action) => {
    try {
      await fetch(`${getBaseUrl()}/api/command`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action })
      })
    } catch (e) {}
  }

  const [isLogsExpanded, setIsLogsExpanded] = useState(false)
  const [logViewMode, setLogViewMode] = useState('human')

  const isPaused = state.status === 'PAUSED';

  return (
    <>
      <AnimatePresence mode="wait">
        {loading ? (
          <Loader key="loader" onComplete={() => setLoading(false)} />
        ) : (
          <motion.div 
            key="app"
            initial={{ opacity: 0, scale: 0.98 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.6, ease: "easeOut" }}
            className="app-container"
            style={{ paddingBottom: isLogsExpanded ? '85vh' : '260px' }}
          >
            {/* Top Navigation HUD */}
            <div className="hud-panel top-nav">
              <div className="title-display">
                <span style={{ fontSize: '1.2rem' }}>NEXUS</span>
                <span style={{ fontWeight: 300 }}>AGI</span>
                <span className="hud-badge cyan">v1.12</span>
              </div>
              
              <div style={{ display: 'flex', gap: '40px', alignItems: 'center' }}>
                <div style={{ display: 'flex', gap: '32px' }}>
                  <div style={{ display: 'flex', flexDirection: 'column' }}>
                    <span className="label-micro">Daily PNL</span>
                    <span className={`mono-data ${state.daily_pnl >= 0 ? 'text-cyan' : 'text-magenta'}`}>
                      <AnimatedNumber value={(state.daily_pnl || 0).toFixed(2)} prefix="₹" />
                    </span>
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column' }}>
                    <span className="label-micro">Available Margin</span>
                    <span className="mono-data">
                      <AnimatedNumber value={(state.funds || 0).toFixed(2)} prefix="₹" />
                    </span>
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column' }}>
                    <span className="label-micro">Executions</span>
                    <span className="mono-data">
                      <AnimatedNumber value={state.trades_today || 0} /> / 6
                    </span>
                  </div>
                </div>

                <div style={{ display: 'flex', gap: '16px', alignItems: 'center', paddingLeft: '24px', borderLeft: '1px solid rgba(255,255,255,0.1)' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginRight: '16px' }}>
                    <div className={`pulse-ring ${isPaused ? 'paused' : ''}`}></div>
                    <span className="label-micro" style={{ color: isPaused ? 'var(--gold-core)' : 'var(--cyan-core)', fontSize: '0.8rem' }}>
                      {state.status}
                    </span>
                  </div>
                  
                  {isPaused ? (
                    <button className="cmd-btn" onClick={() => sendCommand('RESUME')}>RESUME</button>
                  ) : (
                    <button className="cmd-btn" onClick={() => sendCommand('PAUSE')}>PAUSE</button>
                  )}
                  <button className="cmd-btn danger" onClick={() => sendCommand('KILL')}>KILL SWITCH</button>
                </div>
              </div>
            </div>

            {/* Core Arena */}
            <div className="main-arena">
              
              {/* Active Orders */}
              <div className="hud-panel" style={{ display: 'flex', flexDirection: 'column' }}>
                <div className="panel-header">
                  <span className="label-micro" style={{ color: 'var(--text-primary)' }}>ORDER BOOK [LIVE]</span>
                  <span className="hud-badge muted">{Object.keys(state.open_positions || {}).length} ACTIVE</span>
                </div>
                <div className="scroll-zone">
                  {Object.keys(state.open_positions || {}).length === 0 ? (
                    <div style={{ margin: 'auto', textAlign: 'center', color: 'var(--text-muted)' }}>
                      <div className="pulse-ring" style={{ margin: '0 auto 16px', animationDuration: '4s', opacity: 0.5 }}></div>
                      <span className="label-micro">SCANNING MARKETS...</span>
                    </div>
                  ) : (
                    Object.entries(state.open_positions).map(([sym, pos]) => (
                      <motion.div initial={{ opacity: 0, x: -20 }} animate={{ opacity: 1, x: 0 }} key={sym} className="data-card active">
                        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '8px' }}>
                          <span style={{ fontSize: '1.2rem', fontWeight: 600, color: 'var(--text-primary)' }}>{sym}</span>
                          <span className={`mono-data ${(pos.pnl || 0) >= 0 ? 'text-cyan' : 'text-magenta'}`} style={{ fontSize: '1rem' }}>
                            {(pos.pnl || 0) >= 0 ? '+' : ''}₹{(pos.pnl || 0).toFixed(2)}
                          </span>
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span className="label-micro">QTY: {pos.qty} @ ₹{pos.entry_price.toFixed(2)}</span>
                          {pos.t1_hit ? <span className="hud-badge cyan">T1 LOCKED</span> : <span className="hud-badge muted">PENDING</span>}
                        </div>
                        {/* High-tech target visualizer */}
                        <div style={{ marginTop: '12px', height: '2px', background: 'rgba(255,255,255,0.1)', position: 'relative' }}>
                          <div style={{ position: 'absolute', top: '-4px', left: 0, width: '2px', height: '10px', background: 'var(--magenta-core)' }} title="Stop Loss" />
                          <div style={{ position: 'absolute', top: '-4px', right: 0, width: '2px', height: '10px', background: 'var(--cyan-core)' }} title="Target" />
                          <div style={{ position: 'absolute', top: '-2px', left: '50%', width: '6px', height: '6px', borderRadius: '50%', background: 'var(--text-primary)', transform: 'translateX(-50%)' }} />
                        </div>
                      </motion.div>
                    ))
                  )}
                </div>
              </div>

              {/* LLM Neural Net (Center Arena) */}
              <div className="hud-panel" style={{ display: 'flex', flexDirection: 'column', border: '1px solid rgba(0, 240, 255, 0.4)', boxShadow: '0 0 30px rgba(0,240,255,0.1)' }}>
                <div className="panel-header" style={{ background: 'rgba(0, 240, 255, 0.05)' }}>
                  <span className="label-micro" style={{ color: 'var(--cyan-core)', textShadow: 'var(--cyan-glow)' }}>AGENTIC LLM MATRIX</span>
                  <span className="hud-badge cyan">LLM ACTIVE</span>
                </div>
                <div className="scroll-zone">
                  {state.live_signals && state.live_signals.length > 0 ? (
                    state.live_signals.map((sig, i) => (
                      <motion.div initial={{ opacity: 0, scale: 0.95 }} animate={{ opacity: 1, scale: 1 }} key={`sig-${i}`} className={`data-card ${sig.action === 'SELL' ? 'sell' : 'active'}`} style={{ padding: '24px' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '16px' }}>
                          <div>
                            <div style={{ fontSize: '1.5rem', fontWeight: 700, color: 'var(--text-primary)', letterSpacing: '0.05em' }}>{sig.symbol}</div>
                            <div className="label-micro" style={{ marginTop: '4px' }}>AI SCORE: {sig.ai_score ? sig.ai_score.toFixed(1) : (sig.confidence_score ? (sig.confidence_score * 10).toFixed(1) : '9.5')}/10</div>
                          </div>
                          <span className={`hud-badge ${sig.action === 'BUY' ? 'cyan' : 'magenta'}`} style={{ fontSize: '1rem', padding: '6px 12px' }}>
                            {sig.action}
                          </span>
                        </div>
                        <div style={{ background: 'rgba(0,0,0,0.4)', padding: '12px', borderLeft: '2px solid var(--gold-core)', fontFamily: 'JetBrains Mono', fontSize: '0.8rem', color: 'var(--text-muted)', lineHeight: 1.6 }}>
                          {sig.reason || sig.strategy || "Evaluating dynamic execution parameters..."}
                        </div>
                      </motion.div>
                    ))
                  ) : (
                    <div style={{ margin: 'auto', textAlign: 'center', color: 'var(--text-muted)' }}>
                      <span className="label-micro">AWAITING EXECUTION</span>
                    </div>
                  )}
                </div>
              </div>

              {/* Trade History */}
              <div className="hud-panel" style={{ display: 'flex', flexDirection: 'column' }}>
                <div className="panel-header">
                  <span className="label-micro" style={{ color: 'var(--text-primary)' }}>CLOSED POSITIONS</span>
                </div>
                <div className="scroll-zone">
                  {state.closed_positions && state.closed_positions.length > 0 ? (
                    [...state.closed_positions].reverse().map((pos, i) => {
                      const isWin = pos.pnl >= 0;
                      return (
                        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} key={`hist-${i}`} className="data-card" style={{ padding: '12px 16px' }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                            <div>
                              <div style={{ fontWeight: 600, color: 'var(--text-primary)' }}>{pos.symbol}</div>
                              <div className="label-micro" style={{ marginTop: '4px' }}>{pos.direction} QTY: {pos.qty}</div>
                            </div>
                            <div style={{ textAlign: 'right' }}>
                              <div className={`mono-data ${isWin ? 'text-cyan' : 'text-magenta'}`} style={{ fontSize: '1rem' }}>
                                {isWin ? '+' : ''}₹{pos.pnl?.toFixed(2)}
                              </div>
                              <div className="label-micro" style={{ marginTop: '4px' }}>EX: ₹{pos.exit_price?.toFixed(2)}</div>
                            </div>
                          </div>
                        </motion.div>
                      )
                    })
                  ) : (
                    <div style={{ margin: 'auto', textAlign: 'center', color: 'var(--text-muted)' }}>
                      <span className="label-micro">NO CLOSED TRADES</span>
                    </div>
                  )}
                </div>
              </div>
            </div>

            {/* Telemetry Deck (Expandable) */}
            <div className="telemetry-deck" style={{ height: isLogsExpanded ? '85vh' : '260px' }}>
              <div className="log-controls" style={{ display: 'flex', gap: '8px' }}>
                <button className="expand-btn" onClick={() => setIsLogsExpanded(!isLogsExpanded)}>
                  {isLogsExpanded ? '▼ COLLAPSE' : '▲ EXPAND'}
                </button>
                <button className="expand-btn" style={{ background: logViewMode === 'human' ? 'rgba(0, 240, 255, 0.1)' : 'var(--bg-void)' }} onClick={() => setLogViewMode(m => m === 'human' ? 'raw' : 'human')}>
                  {logViewMode === 'human' ? '▤ HUMAN FEED' : '⌨ RAW TERMINAL'}
                </button>
              </div>

              <div className="terminal-box" ref={researcherLogRef}>
                <div className="terminal-header-bar">
                  <span className="label-micro" style={{ color: 'var(--text-primary)' }}>RESEARCHER_NODE.{logViewMode === 'human' ? 'FEED' : 'STREAM'}</span>
                  <span className="pulse-ring" style={{ width: 6, height: 6 }}></span>
                </div>
                {state.logs?.researcher?.length > 0 
                  ? state.logs.researcher
                      .filter(log => logViewMode === 'raw' || (!log.includes('Heartbeat') && !log.includes('Batch downloading')))
                      .map((log, i) => {
                      const text = stripAnsi(log);
                      
                      if (logViewMode === 'human') {
                        let cClass = 'info';
                        let icon = 'ℹ️';
                        if (text.includes('Error') || text.includes('❌') || text.includes('⚠️') || text.includes('CRISIS')) { cClass = 'error'; icon = '⚠️'; }
                        if (text.includes('🧠') || text.includes('LLM Validation')) { cClass = 'warn'; icon = '🧠'; }
                        if (text.includes('✅') || text.includes('🚀')) { cClass = 'info'; icon = '✅'; }
                        
                        return (
                          <div key={`h-res-${i}`} style={{ padding: '12px', background: 'rgba(255,255,255,0.02)', borderLeft: `3px solid var(--${cClass === 'error' ? 'magenta' : (cClass === 'warn' ? 'gold' : 'cyan')}-core)`, marginBottom: '8px', borderRadius: '0 4px 4px 0', overflowX: 'auto' }}>
                            <div style={{ display: 'flex', gap: '8px', alignItems: 'flex-start' }}>
                              <span>{icon}</span>
                              <span style={{ color: 'var(--text-primary)', fontFamily: text.includes('Symbol') || text.includes('   ') ? 'JetBrains Mono' : 'Chakra Petch', fontSize: '0.85rem', lineHeight: 1.5, whiteSpace: text.includes('   ') ? 'pre' : 'pre-wrap', wordBreak: text.includes('   ') ? 'normal' : 'break-word' }}>{text.replace(/\[.*?\]\s*/g, '')}</span>
                            </div>
                          </div>
                        )
                      }

                      // Raw Mode
                      let cClass = 'dim';
                      if (text.includes('Error') || text.includes('❌') || text.includes('⚠️')) cClass = 'error';
                      else if (text.includes('🧠') || text.includes('LLM Validation')) cClass = 'warn';
                      else if (text.includes('✅') || text.includes('🚀')) cClass = 'info';
                      return <div key={i} className={`log-entry ${cClass}`}>{text}</div>;
                    }) 
                  : <div>AWAITING DATA...</div>}
              </div>

              <div className="terminal-box" ref={executorLogRef}>
                <div className="terminal-header-bar">
                  <span className="label-micro" style={{ color: 'var(--text-primary)' }}>EXECUTOR_NODE.{logViewMode === 'human' ? 'FEED' : 'STREAM'}</span>
                  <span className="pulse-ring" style={{ width: 6, height: 6 }}></span>
                </div>
                {(() => {
                  if (!state.logs?.executor?.length) return <div>AWAITING DATA...</div>;
                  const filtered = state.logs.executor.filter(log => logViewMode === 'raw' || !log.includes('Heartbeat'));
                  if (!filtered.length) return <div style={{ color: 'var(--text-muted)', textAlign: 'center', marginTop: '20px', fontSize: '0.8rem' }}>Monitoring for execution triggers...</div>;
                  return filtered.map((log, i) => {
                      const text = stripAnsi(log);
                      
                      if (logViewMode === 'human') {
                        let cClass = 'info';
                        let icon = 'ℹ️';
                        if (text.includes('Error') || text.includes('❌') || text.includes('🔴') || text.includes('REJECTED')) { cClass = 'error'; icon = '🔴'; }
                        if (text.includes('✅') || text.includes('🚀') || text.includes('APPROVED')) { cClass = 'info'; icon = '✅'; }
                        if (text.includes('🧠') || text.includes('LLM Validation')) { cClass = 'warn'; icon = '🧠'; }
                        
                        return (
                          <div key={`h-exe-${i}`} style={{ padding: '12px', background: 'rgba(255,255,255,0.02)', borderLeft: `3px solid var(--${cClass === 'error' ? 'magenta' : (cClass === 'warn' ? 'gold' : 'cyan')}-core)`, marginBottom: '8px', borderRadius: '0 4px 4px 0', overflowX: 'auto' }}>
                            <div style={{ display: 'flex', gap: '8px', alignItems: 'flex-start' }}>
                              <span>{icon}</span>
                              <span style={{ color: 'var(--text-primary)', fontFamily: text.includes('Symbol') || text.includes('   ') ? 'JetBrains Mono' : 'Chakra Petch', fontSize: '0.85rem', lineHeight: 1.5, whiteSpace: text.includes('   ') ? 'pre' : 'pre-wrap', wordBreak: text.includes('   ') ? 'normal' : 'break-word' }}>{text.replace(/\[.*?\]\s*/g, '')}</span>
                            </div>
                          </div>
                        )
                      }

                      // Raw Mode
                      let cClass = 'dim';
                      if (text.includes('Error') || text.includes('❌') || text.includes('🔴') || text.includes('REJECTED')) cClass = 'error';
                      else if (text.includes('✅') || text.includes('🚀') || text.includes('APPROVED')) cClass = 'info';
                      else if (text.includes('🧠') || text.includes('LLM Validation')) cClass = 'warn';
                      return <div key={i} className={`log-entry ${cClass}`}>{text}</div>;
                  });
                })()}
              </div>
            </div>

          </motion.div>
        )}
      </AnimatePresence>
    </>
  )
}

export default App
