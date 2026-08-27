import React, { useState, useEffect } from 'react';
import { 
  Activity, 
  ShieldAlert, 
  TrendingUp, 
  TrendingDown, 
  BarChart3, 
  Zap, 
  Power, 
  Crosshair, 
  History,
  LayoutDashboard,
  AlertCircle
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import io from 'socket.io-client';
import axios from 'axios';

const socket = io('http://localhost:8000');

const StatCard = ({ title, value, subValue, icon: Icon, color, glow }) => (
  <motion.div 
    whileHover={{ scale: 1.02 }}
    className={`glass p-6 rounded-2xl relative overflow-hidden ${glow ? `glow-${color}` : ''}`}
  >
    <div className="flex justify-between items-start">
      <div>
        <p className="text-gray-400 text-sm mb-1">{title}</p>
        <h3 className="text-3xl font-bold tracking-tight">{value}</h3>
        {subValue && <p className={`text-xs mt-1 ${subValue.toString().startsWith('+') ? 'text-nexus-glow' : 'text-nexus-red'}`}>{subValue}</p>}
      </div>
      <div className={`p-3 rounded-xl bg-opacity-10 ${color === 'green' ? 'bg-nexus-glow' : color === 'red' ? 'bg-nexus-red' : 'bg-white'}`}>
        <Icon className={`w-6 h-6 ${color === 'green' ? 'text-nexus-glow' : color === 'red' ? 'text-nexus-red' : 'text-white'}`} />
      </div>
    </div>
  </motion.div>
);

const TradeRow = ({ trade }) => (
  <motion.div 
    initial={{ opacity: 0, x: -20 }}
    animate={{ opacity: 1, x: 0 }}
    className="flex items-center justify-between p-4 glass rounded-xl mb-3 group hover:bg-white/5 transition-colors"
  >
    <div className="flex items-center gap-4">
      <div className={`w-1 h-10 rounded-full ${trade.direction === 'BUY' ? 'bg-nexus-glow shadow-[0_0_10px_#00ff88]' : 'bg-nexus-red shadow-[0_0_10px_#ff3333]'}`} />
      <div>
        <h4 className="font-bold text-lg">{trade.symbol}</h4>
        <div className="flex items-center gap-2 text-xs text-gray-400">
          <span className={trade.direction === 'BUY' ? 'text-nexus-glow' : 'text-nexus-red'}>{trade.direction}</span>
          <span>•</span>
          <span>{trade.qty} Qty</span>
          <span>•</span>
          <span>₹{trade.entry_price}</span>
        </div>
      </div>
    </div>
    
    <div className="text-right">
      <div className={`text-xl font-bold ${trade.pnl >= 0 ? 'text-nexus-glow' : 'text-nexus-red'}`}>
        {trade.pnl >= 0 ? '+' : ''}₹{trade.pnl.toFixed(2)}
      </div>
      <div className="text-[10px] text-gray-500 uppercase tracking-widest">{trade.pnl_pct.toFixed(2)}% ROI</div>
    </div>
  </motion.div>
);

function App() {
  const [activeTab, setActiveTab] = useState('dashboard');
  const [systemState, setSystemState] = useState(null);
  const [mythosMemory, setMythosMemory] = useState({});
  const [logs, setLogs] = useState([]);
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    // Fetch mythos memory
    const fetchMemory = async () => {
      try {
        const res = await axios.get('http://localhost:8000/api/mythos_memory');
        setMythosMemory(res.data);
      } catch (e) {}
    };
    fetchMemory();
    const memInterval = setInterval(fetchMemory, 5000);

    socket.on('connect', () => setConnected(true));
    socket.on('disconnect', () => setConnected(false));
    
    socket.on('state_update', (data) => {
      setSystemState(data);
    });

    return () => {
      clearInterval(memInterval);
      socket.off('connect');
      socket.off('disconnect');
      socket.off('state_update');
    };
  }, []);

  const handleFlatten = async () => {
    if (confirm("FORCE FLATTEN: Close all positions immediately?")) {
      try {
        await axios.post('http://localhost:8000/api/flatten');
        alert("Flatten order sent.");
      } catch (e) { alert("Flatten failed."); }
    }
  };

  const handleKill = async () => {
    if (confirm("EMERGENCY KILL: Stop all engine processes?")) {
      try {
        await axios.post('http://localhost:8000/api/kill');
        alert("Kill signal sent.");
      } catch (e) { alert("Kill failed."); }
    }
  };

  if (!systemState) {
    return (
      <div className="min-h-screen bg-nexus-black text-white flex items-center justify-center">
        <div className="flex flex-col items-center gap-4">
          <Zap className="w-12 h-12 text-nexus-glow animate-pulse" />
          <p className="text-gray-500 font-mono tracking-widest">INITIALIZING MISSION CONTROL...</p>
        </div>
      </div>
    );
  }

  const openPositions = systemState.positions ? Object.values(systemState.positions).filter(p => p.status === 'OPEN') : [];

  return (
    <div className="min-h-screen bg-nexus-black text-white flex">
      {/* Sidebar */}
      <nav className="w-20 lg:w-64 border-r border-white/5 flex flex-col p-4 gap-8">
        <div className="flex items-center gap-3 px-4 py-8">
          <div className="w-10 h-10 bg-nexus-glow rounded-xl flex items-center justify-center shadow-[0_0_20px_rgba(0,255,136,0.3)]">
            <Zap className="text-black fill-black" />
          </div>
          <span className="text-2xl font-black tracking-tighter hidden lg:block">NEXUS</span>
        </div>
        
        <div className="flex flex-col gap-2">
          {[
            { id: 'dashboard', icon: LayoutDashboard, label: 'Mission Control' },
            { id: 'strategy', icon: Crosshair, label: 'Bleed Harvest' },
            { id: 'watchlist', icon: BarChart3, label: 'Researcher' },
            { id: 'history', icon: History, label: 'Trade Journal' }
          ].map(item => (
            <button
              key={item.id}
              onClick={() => setActiveTab(item.id)}
              className={`flex items-center gap-4 px-4 py-4 rounded-2xl transition-all ${activeTab === item.id ? 'bg-nexus-glow/10 text-nexus-glow shadow-[0_0_15px_rgba(0,255,136,0.05)]' : 'text-gray-500 hover:text-white hover:bg-white/5'}`}
            >
              <item.icon className="w-6 h-6" />
              <span className="font-semibold hidden lg:block">{item.label}</span>
            </button>
          ))}
        </div>
        
        <div className="mt-auto">
          <div className="glass p-4 rounded-2xl mb-4 hidden lg:block">
            <div className={`flex items-center gap-2 text-xs mb-2 ${connected ? 'text-nexus-glow' : 'text-nexus-red'}`}>
              <div className={`w-2 h-2 rounded-full ${connected ? 'bg-nexus-glow animate-pulse' : 'bg-nexus-red'}`} />
              {connected ? 'SYSTEM ONLINE' : 'BACKEND OFFLINE'}
            </div>
            <div className="text-[10px] text-gray-500">Regime: {systemState.current_regime || 'DETECTION...'}</div>
          </div>
          <button 
            onClick={handleKill}
            className="w-full flex items-center justify-center gap-3 py-4 bg-nexus-red/10 text-nexus-red rounded-2xl hover:bg-nexus-red hover:text-white transition-all group"
          >
            <Power className="w-6 h-6" />
            <span className="font-bold hidden lg:block">KILL SWITCH</span>
          </button>
        </div>
      </nav>

      {/* Main Content */}
      <main className="flex-1 p-8 lg:p-12 overflow-y-auto">
        <header className="flex justify-between items-center mb-12">
          <div>
            <h1 className="text-4xl font-black tracking-tight mb-2 uppercase">
              {activeTab === 'dashboard' ? 'Mission Control' : activeTab}
            </h1>
            <p className="text-gray-500 flex items-center gap-2 font-mono">
              <Activity className="w-4 h-4 text-nexus-glow" /> 
              {systemState.last_research_update ? `Last update: ${new Date(systemState.last_research_update).toLocaleTimeString()}` : 'SCANNING MARKET...'}
            </p>
          </div>
          
          <div className="flex gap-4">
            <div className="glass px-6 py-3 rounded-2xl flex items-center gap-4">
              <div className="text-right">
                <p className="text-[10px] text-gray-500 uppercase tracking-widest font-bold">Margin Avail.</p>
                <p className="text-xl font-bold">₹{(systemState.available_margin || 0).toLocaleString()}</p>
              </div>
            </div>
          </div>
        </header>

        {activeTab === 'dashboard' && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
            {/* Top Row Stats */}
            <StatCard 
              title="Daily Realized P&L" 
              value={`₹${(systemState.daily_pnl || 0).toLocaleString()}`}
              subValue={`${systemState.daily_pnl >= 0 ? '+' : ''}${systemState.daily_pnl_pct || 0}% from start`}
              icon={TrendingUp}
              color="green"
              glow={systemState.daily_pnl > 0}
            />
            <StatCard 
              title="Trade Frequency" 
              value={`${systemState.trades_today || 0}/6`}
              subValue="Daily trade limit"
              icon={Zap}
              color="blue"
            />
            <StatCard 
              title="Open Positions" 
              value={openPositions.length}
              subValue="Current risk exposure"
              icon={BarChart3}
              color="red"
            />

            {/* Middle Column - Active Trades */}
            <div className="lg:col-span-2 space-y-6">
              <div className="flex items-center justify-between">
                <h2 className="text-2xl font-bold tracking-tight">Active Positions</h2>
                <button 
                  onClick={handleFlatten}
                  className="text-xs text-nexus-red uppercase tracking-widest font-black hover:underline px-4 py-2 border border-nexus-red/30 rounded-lg bg-nexus-red/5"
                >
                  Force Flatten
                </button>
              </div>
              
              <div className="min-h-[200px]">
                <AnimatePresence mode="popLayout">
                  {openPositions.length > 0 ? (
                    openPositions.map((trade, i) => (
                      <TradeRow key={trade.symbol} trade={trade} />
                    ))
                  ) : (
                    <div className="glass h-32 rounded-2xl flex items-center justify-center text-gray-600 font-mono italic">
                      NO OPEN POSITIONS
                    </div>
                  )}
                </AnimatePresence>
              </div>

              {/* Cognitive Stream Section */}
              <div className="space-y-4">
                <h2 className="text-2xl font-bold tracking-tight text-nexus-glow flex items-center gap-2">
                  <Activity className="w-6 h-6 animate-pulse-slow" /> Cognitive Stream
                </h2>
                <div className="glass cognitive-stream rounded-2xl h-80 p-6 font-mono text-xs overflow-y-auto space-y-4">
                  {Object.keys(mythosMemory).length > 0 ? (
                    Object.entries(mythosMemory).slice(-10).map(([sym, data], i) => (
                      <motion.div 
                        initial={{ opacity: 0, y: 10 }}
                        animate={{ opacity: 1, y: 0 }}
                        key={sym} 
                        className="p-3 bg-nexus-glow/5 border border-nexus-glow/10 rounded-xl"
                      >
                        <div className="flex justify-between items-center mb-2">
                          <span className="text-nexus-glow font-bold text-sm">{sym}</span>
                          <span className="text-gray-500">{new Date(data.timestamp).toLocaleTimeString()}</span>
                        </div>
                        <p className="text-gray-300 leading-relaxed italic border-l-2 border-nexus-glow/30 pl-3">
                          "{data.thesis}"
                        </p>
                      </motion.div>
                    ))
                  ) : (
                    <>
                      {(systemState.recent_activity || []).map((msg, i) => (
                        <div key={i} className="flex gap-4 border-b border-white/5 pb-2 last:border-0">
                          <span className="text-nexus-cyan whitespace-nowrap">[{new Date().toLocaleTimeString()}]</span>
                          <span className="text-gray-300 leading-relaxed">{msg}</span>
                        </div>
                      ))}
                      {(!systemState.recent_activity || systemState.recent_activity.length === 0) && (
                        <div className="text-nexus-glow animate-pulse">{'>>>'} AWAKENING MYTHOS CONSCIOUSNESS...</div>
                      )}
                    </>
                  )}
                </div>
              </div>
            </div>

            {/* Right Column - Strategy Control */}
              <div className="glass p-8 rounded-3xl border-nexus-cyan/20 relative overflow-hidden bg-gradient-to-b from-nexus-cyan/5 to-transparent">
                <div className="absolute top-0 right-0 p-4 opacity-10">
                  <Activity className="w-16 h-16 text-nexus-cyan" />
                </div>
                <h3 className="text-xl font-bold mb-6 flex items-center gap-2">
                  <Activity className="text-nexus-cyan w-5 h-5 animate-pulse" /> 
                  AGI Node Map
                </h3>
                <div className="space-y-4">
                  <div className="grid grid-cols-2 gap-4">
                    <div className="p-3 bg-white/5 rounded-xl border border-white/5">
                      <div className="text-[10px] text-gray-500 uppercase tracking-widest mb-1">Conviction Node</div>
                      <div className="text-nexus-glow font-bold">1.5x Size</div>
                    </div>
                    <div className="p-3 bg-white/5 rounded-xl border border-white/5">
                      <div className="text-[10px] text-gray-500 uppercase tracking-widest mb-1">Phoenix Node</div>
                      <div className="text-nexus-glow font-bold">ACTIVE</div>
                    </div>
                    <div className="p-3 bg-white/5 rounded-xl border border-white/5">
                      <div className="text-[10px] text-gray-500 uppercase tracking-widest mb-1">Regime Bias</div>
                      <div className="text-white font-bold">{systemState.current_regime || 'NEUTRAL'}</div>
                    </div>
                    <div className="p-3 bg-white/5 rounded-xl border border-white/5">
                      <div className="text-[10px] text-gray-500 uppercase tracking-widest mb-1">Nightly Brain</div>
                      <div className="text-nexus-cyan font-bold animate-pulse">STANDBY</div>
                    </div>
                  </div>
                  
                  <div className="mt-8 pt-6 border-t border-white/5">
                    <div className="flex justify-between text-[10px] text-gray-500 mb-2 uppercase tracking-widest font-bold">
                      <span>Neural Capacity Limit</span>
                      <span>{Math.round((systemState.trades_today || 0) / 6 * 100)}%</span>
                    </div>
                    <div className="h-1.5 bg-white/5 rounded-full overflow-hidden">
                      <motion.div 
                        initial={{ width: 0 }}
                        animate={{ width: `${((systemState.trades_today || 0) / 6) * 100}%` }}
                        className="h-full bg-nexus-cyan shadow-[0_0_10px_#00ffff]" 
                      />
                    </div>
                  </div>
                </div>
              </div>

              <div className="glass p-8 rounded-3xl border-nexus-red/20 bg-nexus-red/5">
                <div className="flex items-center gap-3 mb-6">
                  <ShieldAlert className="text-nexus-red w-6 h-6" />
                  <h3 className="text-xl font-bold text-white uppercase tracking-tight">Security</h3>
                </div>
                <p className="text-xs text-gray-400 mb-8 leading-relaxed">
                  System is directly linked to Upstox API. The Kill Switch will terminate all active logic processes immediately.
                </p>
                <div className="space-y-3">
                  <button 
                    onClick={handleFlatten}
                    className="w-full py-4 bg-nexus-red/20 text-nexus-red font-black rounded-2xl border border-nexus-red/30 hover:bg-nexus-red hover:text-white transition-all shadow-[0_0_20px_rgba(255,51,51,0.1)]"
                  >
                    FLATTEN ALL
                  </button>
                </div>
              </div>
            </div>
          )}
        </main>
    </div>
  );
}

export default App;
