import React, { useEffect, useState, useCallback, memo } from 'react'
import { Mic, Settings, Activity, Bookmark, FileText } from 'lucide-react'
import VoiceCompanion from './components/VoiceCompanion'
import ConfigManager from './components/ConfigManager'
import UsageDashboard from './components/UsageDashboard'
import MemoryManager from './components/MemoryManager'
import DebugLogsPanel from './components/DebugLogsPanel'

const IstClock = memo(function IstClock() {
  const [istClock, setIstClock] = useState('')
  useEffect(() => {
    const updateClock = () => {
      try {
        setIstClock(
          new Date()
            .toLocaleTimeString('en-IN', {
              timeZone: 'Asia/Kolkata',
              hour: '2-digit',
              minute: '2-digit',
              second: '2-digit',
              hour12: true,
            })
            .toUpperCase() + ' IST'
        )
      } catch {
        setIstClock(new Date().toLocaleTimeString())
      }
    }
    updateClock()
    const id = setInterval(updateClock, 1000)
    return () => clearInterval(id)
  }, [])
  return <span>{istClock}</span>
})

const TelemetryStrip = memo(function TelemetryStrip({ sysStatus }) {
  if (!sysStatus) return null
  const badge = (label, ok, active) => (
    <span
      className={`px-2 py-0.5 rounded border text-[10px] font-mono flex items-center gap-1.5 ${
        ok
          ? active
            ? 'border-cyan-400/50 bg-cyan-500/15 text-cyan-200'
            : 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
          : 'border-zinc-800 bg-zinc-900 text-zinc-500'
      }`}
    >
      <span className={`w-1.5 h-1.5 rounded-full ${ok ? 'bg-emerald-400' : 'bg-rose-500/70'}`} />
      {label}
    </span>
  )
  return (
    <div className="flex flex-wrap items-center gap-2 mb-5 pb-3 border-b border-cyan-500/15">
      <span className="text-[10px] font-mono uppercase tracking-widest text-zinc-500 mr-1">NODES:</span>
      {badge('LOQ GPU AI', sysStatus.primary_ollama, !sysStatus.use_fallback_server)}
      {badge('LOQ TTS', sysStatus.primary_kokoro, !sysStatus.use_fallback_server)}
      {badge('DEBIAN BACKUP AI', sysStatus.backup_ollama, sysStatus.use_fallback_server)}
      {badge('DEBIAN TTS', sysStatus.backup_kokoro, sysStatus.use_fallback_server)}
      {badge('ALARM', sysStatus.alarm_server, false)}
    </div>
  )
})

export default function App() {
  const [tab, setTab] = useState('voice')
  const [actions, setActions] = useState([])
  const [memories, setMemories] = useState([])
  const [settings, setSettings] = useState({
    wake_word: 'jarvis',
    kokoro_voice: 'bm_george+hm_psi',
    persistent_call_mode: 'true',
    conversation_timeout_sec: '25',
  })
  const [logs, setLogs] = useState([])
  const [usage, setUsage] = useState(null)
  const [debugLogs, setDebugLogs] = useState([])
  const [sysStatus, setSysStatus] = useState(null)

  const fetchAll = useCallback(async () => {
    try {
      const [aRes, mRes, sRes, lRes, uRes, stRes] = await Promise.all([
        fetch('/api/actions'),
        fetch('/api/memories'),
        fetch('/api/settings'),
        fetch('/api/logs'),
        fetch('/api/usage'),
        fetch('/api/system/status'),
      ])
      if (aRes.ok) setActions(await aRes.json())
      if (mRes.ok) setMemories(await mRes.json())
      if (sRes.ok) setSettings(await sRes.json())
      if (lRes.ok) setLogs(await lRes.json())
      if (uRes.ok) setUsage(await uRes.json())
      if (stRes.ok) setSysStatus(await stRes.json())
    } catch (e) {
      console.error('Failed loading Brain state:', e)
    }
  }, [])

  const fetchDebugLogs = useCallback(async () => {
    try {
      const resp = await fetch('/api/debug-logs?limit=200')
      if (resp.ok) {
        const data = await resp.json()
        setDebugLogs(data.logs || [])
      }
    } catch {}
  }, [])

  const clearDebugLogs = useCallback(async () => {
    await fetch('/api/debug-logs', { method: 'DELETE' })
    setDebugLogs([])
  }, [])

  useEffect(() => {
    fetchAll()
  }, [fetchAll])

  return (
    <div className="min-h-screen bg-[#05080d] text-zinc-100 px-5 py-5 max-w-6xl mx-auto font-sans">
      <header className="flex flex-wrap items-center justify-between gap-4 mb-4 pb-4 border-b border-cyan-500/20">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-full border border-cyan-400/60 bg-cyan-500/10 flex items-center justify-center">
            <div className="w-3.5 h-3.5 rounded-full bg-cyan-400" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold tracking-[0.24em] text-cyan-300">J.A.R.V.I.S.</h1>
              <span className="text-[10px] font-mono px-1.5 py-0.5 rounded border border-cyan-500/30 text-cyan-400 bg-cyan-500/10">
                v4.7
              </span>
            </div>
            <div className="flex items-center gap-2 text-[11px] font-mono text-zinc-400">
              <span className="text-emerald-400">ONLINE</span>
              <span>•</span>
              <IstClock />
            </div>
          </div>
        </div>
        <nav className="flex flex-wrap gap-1.5 bg-zinc-900/90 p-1 rounded-xl border border-cyan-500/20">
          <button onClick={() => setTab('voice')} className={`px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-colors ${tab === 'voice' ? 'bg-cyan-600 text-white' : 'text-zinc-400 hover:text-cyan-200'}`}>
            <Mic className="w-3.5 h-3.5" /> HUD
          </button>
          <button onClick={() => { setTab('memory'); fetchAll() }} className={`px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-colors ${tab === 'memory' ? 'bg-cyan-600 text-white' : 'text-zinc-400 hover:text-cyan-200'}`}>
            <Bookmark className="w-3.5 h-3.5" /> Memory
          </button>
          <button onClick={() => { setTab('usage'); fetchAll() }} className={`px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-colors ${tab === 'usage' ? 'bg-cyan-600 text-white' : 'text-zinc-400 hover:text-cyan-200'}`}>
            <Activity className="w-3.5 h-3.5" /> Usage
          </button>
          <button onClick={() => { setTab('debug'); fetchDebugLogs() }} className={`px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-colors ${tab === 'debug' ? 'bg-cyan-600 text-white' : 'text-zinc-400 hover:text-cyan-200'}`}>
            <FileText className="w-3.5 h-3.5" /> Debug Logs
          </button>
          <button onClick={() => setTab('config')} className={`px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-colors ${tab === 'config' ? 'bg-cyan-600 text-white' : 'text-zinc-400 hover:text-cyan-200'}`}>
            <Settings className="w-3.5 h-3.5" /> Brain Config
          </button>
        </nav>
      </header>

      <TelemetryStrip sysStatus={sysStatus} />

      {tab === 'voice' ? (
        <VoiceCompanion settings={settings} logs={logs} onRefreshLogs={fetchAll} onConversationReset={fetchAll} />
      ) : tab === 'memory' ? (
        <MemoryManager memories={memories} onRefresh={fetchAll} />
      ) : tab === 'usage' ? (
        <UsageDashboard usage={usage} onRefresh={fetchAll} />
      ) : tab === 'debug' ? (
        <DebugLogsPanel debugLogs={debugLogs} onRefresh={fetchDebugLogs} onClear={clearDebugLogs} />
      ) : (
        <ConfigManager actions={actions} settings={settings} onRefresh={fetchAll} />
      )}
    </div>
  )
}
