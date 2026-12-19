import React, { useState, useEffect, useCallback, memo } from 'react'
import { Plus, Trash2, Save, RefreshCw, Bell, Puzzle, Square } from 'lucide-react'

const KOKORO_VOICES = [
  ['bm_george+hm_psi', 'Indian-English Male Blend (bm_george + hm_psi)'],
  ['bf_emma+hf_alpha', 'Indian-English Female Blend (bf_emma + hf_alpha)'],
  ['am_michael+hm_omega', 'Indian-English Male Blend 2 (am_michael + hm_omega)'],
  ['af_heart+hf_beta', 'Indian-English Female Blend 2 (af_heart + hf_beta)'],
  ['bm_george', 'bm_george (Male, British)'],
  ['bf_emma', 'bf_emma (Female, British)'],
  ['bf_alice', 'bf_alice (Female, British)'],
  ['af_heart', 'af_heart (Female, US — Warm & Natural)'],
  ['af_bella', 'af_bella (Female, US — Energetic)'],
  ['af_nova', 'af_nova (Female, US)'],
  ['am_michael', 'am_michael (Male, US)'],
  ['hf_alpha', 'hf_alpha (Female, Hindi)'],
  ['hf_beta', 'hf_beta (Female, Hindi)'],
  ['hm_omega', 'hm_omega (Male, Hindi)'],
  ['hm_psi', 'hm_psi (Male, Hindi)'],
]

function ConfigManager({ actions, settings, onRefresh }) {
  const [localSettings, setLocalSettings] = useState(settings)
  const [savingSettings, setSavingSettings] = useState(false)
  const [ollamaModels, setOllamaModels] = useState([])
  const [loadingModels, setLoadingModels] = useState(false)

  const [alarms, setAlarms] = useState([])
  const [alarmError, setAlarmError] = useState(null)
  const [alarmForm, setAlarmForm] = useState({ id: null, time: '', minutes_from_now: '', label: 'Alarm' })
  const [plugins, setPlugins] = useState({ count: 0, tools: [], errors: [] })

  useEffect(() => { setLocalSettings(settings) }, [settings])

  const fetchOllamaModels = useCallback(async () => {
    setLoadingModels(true)
    try {
      const resp = await fetch('/api/ollama/models')
      if (resp.ok) {
        const data = await resp.json()
        if (Array.isArray(data.models)) setOllamaModels(data.models)
      }
    } catch {}
    setLoadingModels(false)
  }, [])

  const fetchAlarms = useCallback(async () => {
    try {
      const resp = await fetch('/api/alarms')
      const data = await resp.json()
      if (data.ok && data.data && Array.isArray(data.data.alarms)) {
        setAlarms(data.data.alarms)
        setAlarmError(null)
      } else {
        setAlarmError(data.error || `Status ${data.status_code || 'err'}`)
      }
    } catch (e) { setAlarmError(e.message) }
  }, [])

  const fetchPlugins = useCallback(async () => {
    try {
      const resp = await fetch('/api/plugins')
      if (resp.ok) setPlugins(await resp.json())
    } catch {}
  }, [])

  const handleReloadPlugins = async () => {
    const resp = await fetch('/api/plugins/reload', { method: 'POST' })
    if (resp.ok) setPlugins(await resp.json())
  }

  useEffect(() => {
    fetchOllamaModels()
    fetchAlarms()
    fetchPlugins()
  }, [fetchOllamaModels, fetchAlarms, fetchPlugins])

  const handleSaveAlarm = async (e) => {
    e.preventDefault()
    const payload = {
      label: alarmForm.label || 'Alarm',
      time: alarmForm.time || null,
      minutes_from_now: alarmForm.minutes_from_now ? parseInt(alarmForm.minutes_from_now, 10) : null,
    }
    await fetch(alarmForm.id ? `/api/alarms/${alarmForm.id}` : '/api/alarms', {
      method: alarmForm.id ? 'PUT' : 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    setAlarmForm({ id: null, time: '', minutes_from_now: '', label: 'Alarm' })
    fetchAlarms()
  }

  const handleDeleteAlarm = async (id) => {
    await fetch(`/api/alarms/${id}`, { method: 'DELETE' })
    fetchAlarms()
  }

  const saveSettings = async (e) => {
    e.preventDefault()
    setSavingSettings(true)
    await fetch('/api/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(localSettings),
    })
    setSavingSettings(false)
    onRefresh()
    fetchOllamaModels()
    fetchAlarms()
  }

  const currentPrimary = localSettings.ollama_model || ''
  const currentSecondary = localSettings.ollama_secondary_model || 'qwen3:4b'
  const buildOpts = (cur) => ollamaModels.includes(cur) ? ollamaModels : (cur ? [cur, ...ollamaModels] : ollamaModels)
  const dualOn = String(localSettings.dual_model_enabled ?? 'true') === 'true'
  const fallbackOn = String(localSettings.use_fallback_server ?? 'false') === 'true'
  const callModeOn = String(localSettings.persistent_call_mode ?? 'true') === 'true'

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
      <div className="lg:col-span-8 space-y-6">
        <div className="bg-zinc-900/70 border border-zinc-800 rounded-2xl p-6">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-zinc-400 flex items-center gap-2">
              <Bell className="w-4 h-4 text-amber-400" /> Debian Alarm Server Actions
            </h2>
            <div className="flex gap-2">
              <button onClick={() => fetch('/api/alarms/stop', { method: 'POST' })} className="px-3 py-1 rounded-lg bg-rose-600/80 hover:bg-rose-500 text-xs flex items-center gap-1">
                <Square className="w-3 h-3 fill-current" /> Stop
              </button>
              <button onClick={fetchAlarms} className="px-3 py-1 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-xs flex items-center gap-1">
                <RefreshCw className="w-3 h-3" /> Refresh
              </button>
            </div>
          </div>
          <form onSubmit={handleSaveAlarm} className="grid grid-cols-1 sm:grid-cols-4 gap-3 mb-4 text-xs">
            <input value={alarmForm.time} onChange={(e) => setAlarmForm({ ...alarmForm, time: e.target.value, minutes_from_now: '' })} placeholder="HH:MM" className="bg-zinc-950 border border-zinc-800 rounded-lg px-3 py-2 font-mono" />
            <input type="number" min="1" value={alarmForm.minutes_from_now} onChange={(e) => setAlarmForm({ ...alarmForm, minutes_from_now: e.target.value, time: '' })} placeholder="OR mins from now" className="bg-zinc-950 border border-zinc-800 rounded-lg px-3 py-2 font-mono" />
            <input value={alarmForm.label} onChange={(e) => setAlarmForm({ ...alarmForm, label: e.target.value })} placeholder="Label" className="bg-zinc-950 border border-zinc-800 rounded-lg px-3 py-2" />
            <button type="submit" className="px-3 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 font-medium flex items-center justify-center gap-1">
              <Plus className="w-3.5 h-3.5" /> {alarmForm.id ? 'Update' : 'Add'}
            </button>
          </form>
          {alarmError && <p className="text-xs text-rose-400 mb-2">{alarmError}</p>}
          <div className="space-y-2">
            {alarms.map((a) => (
              <div key={a.id} className="flex items-center justify-between p-3 rounded-xl bg-zinc-950 border border-zinc-800 text-xs">
                <div><span className="font-mono text-sm text-zinc-100 mr-2">{a.time}</span><span className="text-zinc-300">{a.label}</span><span className="ml-2 text-zinc-500">#{a.id}</span></div>
                <div className="flex gap-2">
                  <button onClick={() => setAlarmForm({ id: a.id, time: a.time, minutes_from_now: '', label: a.label || 'Alarm' })} className="px-2.5 py-1 rounded bg-zinc-800 hover:bg-zinc-700">Edit</button>
                  <button onClick={() => handleDeleteAlarm(a.id)} className="p-1.5 rounded bg-zinc-800 hover:bg-rose-900/60 text-rose-400"><Trash2 className="w-3.5 h-3.5" /></button>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-zinc-900/70 border border-zinc-800 rounded-2xl p-6">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-zinc-400 flex items-center gap-2">
              <Puzzle className="w-4 h-4 text-violet-400" /> Drop-in Python Plugins ({plugins.count})
            </h2>
            <button onClick={handleReloadPlugins} className="px-3 py-1 rounded-lg bg-violet-600/80 hover:bg-violet-500 text-xs flex items-center gap-1">
              <RefreshCw className="w-3 h-3" /> Reload Plugins
            </button>
          </div>
          <div className="space-y-2">
            {(plugins.tools || []).map((t) => (
              <div key={t.name} className="p-3 rounded-xl bg-zinc-950 border border-zinc-800 text-xs flex justify-between">
                <div><span className="font-mono text-violet-300">{t.name}</span><p className="text-zinc-400 mt-0.5">{t.description}</p></div>
                <span className="text-zinc-500 font-mono">{t.source_file}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="lg:col-span-4 bg-zinc-900/70 border border-zinc-800 rounded-2xl p-6">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-zinc-400 mb-4">Brain Settings</h2>
        <form onSubmit={saveSettings} className="space-y-3.5 text-sm">
          <div>
            <label className="block text-xs text-zinc-400 mb-1">Primary Ollama URL (RTX 5050)</label>
            <input value={localSettings.ollama_url || ''} onChange={(e) => setLocalSettings({ ...localSettings, ollama_url: e.target.value })} className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-2 text-xs font-mono" />
          </div>

          <label className="flex items-center justify-between p-2.5 rounded-xl bg-zinc-950 border border-amber-500/30 cursor-pointer">
            <span className="text-xs text-amber-200">Use Debian Backup AI Server</span>
            <input
              type="checkbox"
              checked={fallbackOn}
              onChange={(e) => setLocalSettings({ ...localSettings, use_fallback_server: e.target.checked ? 'true' : 'false' })}
              className="w-4 h-4 accent-amber-500"
            />
          </label>

          <div className="space-y-2 p-3 rounded-xl bg-zinc-950/70 border border-zinc-800">
            <div>
              <label className="block text-xs text-zinc-400 mb-1">Backup Ollama URL (Debian)</label>
              <input value={localSettings.fallback_ollama_url || 'http://192.168.50.1:11435'} onChange={(e) => setLocalSettings({ ...localSettings, fallback_ollama_url: e.target.value })} className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-1.5 text-xs font-mono" />
            </div>
            <div>
              <label className="block text-xs text-zinc-400 mb-1">Backup Model</label>
              <input value={localSettings.fallback_ollama_model || 'qwen2.5:1.5b'} onChange={(e) => setLocalSettings({ ...localSettings, fallback_ollama_model: e.target.value })} className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-1.5 text-xs font-mono" />
            </div>
            <div>
              <label className="block text-xs text-zinc-400 mb-1">Backup Kokoro URL (Debian)</label>
              <input value={localSettings.fallback_kokoro_url || 'http://192.168.50.1:8881'} onChange={(e) => setLocalSettings({ ...localSettings, fallback_kokoro_url: e.target.value })} className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-1.5 text-xs font-mono" />
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="block text-xs text-zinc-400">Primary Model (Fast / Instruct)</label>
              <button type="button" onClick={fetchOllamaModels} className="text-[11px] text-cyan-400 flex items-center gap-1">
                <RefreshCw className={`w-3 h-3 ${loadingModels ? 'animate-spin' : ''}`} /> Refresh
              </button>
            </div>
            <select value={currentPrimary} onChange={(e) => setLocalSettings({ ...localSettings, ollama_model: e.target.value })} className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-2 text-xs font-mono">
              {buildOpts(currentPrimary).map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
          </div>

          <div>
            <label className="block text-xs text-zinc-400 mb-1">Secondary Model (Deep Reasoning)</label>
            <select value={currentSecondary} onChange={(e) => setLocalSettings({ ...localSettings, ollama_secondary_model: e.target.value })} className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-2 text-xs font-mono">
              {buildOpts(currentSecondary).map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
          </div>

          <label className="flex items-center justify-between p-2.5 rounded-xl bg-zinc-950 border border-zinc-800 cursor-pointer">
            <span className="text-xs text-zinc-200">Enable Dual-Model Escalation</span>
            <input type="checkbox" checked={dualOn} onChange={(e) => setLocalSettings({ ...localSettings, dual_model_enabled: e.target.checked ? 'true' : 'false' })} className="w-4 h-4 accent-cyan-500" />
          </label>

          <div className="grid grid-cols-2 gap-3 pt-1">
            <div>
              <label className="block text-xs text-zinc-400 mb-1">Humor: {localSettings.humor_level ?? '0.6'}</label>
              <input type="range" min="0" max="1" step="0.1" value={localSettings.humor_level ?? '0.6'} onChange={(e) => setLocalSettings({ ...localSettings, humor_level: e.target.value })} className="w-full accent-cyan-500" />
            </div>
            <div>
              <label className="block text-xs text-zinc-400 mb-1">Temp: {localSettings.temperature ?? '0.7'}</label>
              <input type="range" min="0" max="1.2" step="0.05" value={localSettings.temperature ?? '0.7'} onChange={(e) => setLocalSettings({ ...localSettings, temperature: e.target.value })} className="w-full accent-cyan-500" />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-zinc-400 mb-1">num_ctx</label>
              <input type="number" value={localSettings.num_ctx ?? '4096'} onChange={(e) => setLocalSettings({ ...localSettings, num_ctx: e.target.value })} className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-1.5 text-xs font-mono" />
            </div>
            <div>
              <label className="block text-xs text-zinc-400 mb-1">num_predict</label>
              <input type="number" value={localSettings.num_predict ?? '160'} onChange={(e) => setLocalSettings({ ...localSettings, num_predict: e.target.value })} className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-1.5 text-xs font-mono" />
            </div>
          </div>

          <div>
            <label className="block text-xs text-zinc-400 mb-1">Kokoro Voice</label>
            <select value={localSettings.kokoro_voice || 'bm_george+hm_psi'} onChange={(e) => setLocalSettings({ ...localSettings, kokoro_voice: e.target.value })} className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-2 text-xs font-mono">
              {KOKORO_VOICES.map(([val, label]) => <option key={val} value={val}>{label}</option>)}
            </select>
          </div>

          <div>
            <label className="block text-xs text-zinc-400 mb-1">MacroDeck URL</label>
            <input value={localSettings.macrodeck_url || ''} onChange={(e) => setLocalSettings({ ...localSettings, macrodeck_url: e.target.value })} placeholder="http://192.168.50.1:8091" className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-2 text-xs font-mono" />
          </div>

          <div>
            <label className="block text-xs text-zinc-400 mb-1">Alarm Server URL</label>
            <input value={localSettings.alarm_server_url || ''} onChange={(e) => setLocalSettings({ ...localSettings, alarm_server_url: e.target.value })} placeholder="http://192.168.50.1:5057" className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3 py-2 text-xs font-mono" />
          </div>

          <label className="flex items-center justify-between p-2.5 rounded-xl bg-zinc-950 border border-zinc-800 cursor-pointer">
            <span className="text-xs text-zinc-200">Persistent Call Mode</span>
            <input type="checkbox" checked={callModeOn} onChange={(e) => setLocalSettings({ ...localSettings, persistent_call_mode: e.target.checked ? 'true' : 'false' })} className="w-4 h-4 accent-cyan-500" />
          </label>

          <button type="submit" disabled={savingSettings} className="w-full py-2.5 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-xs font-medium flex items-center justify-center gap-2">
            <Save className="w-4 h-4" /> {savingSettings ? 'Saving...' : 'Save Settings'}
          </button>
        </form>
      </div>
    </div>
  )
}

export default memo(ConfigManager)
