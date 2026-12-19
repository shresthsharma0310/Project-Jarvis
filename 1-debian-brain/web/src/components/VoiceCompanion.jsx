import React, { useState, useRef, useEffect, memo } from 'react'
import { Mic, MicOff, Send, Volume2, Cpu, Clock, Square, MessageCircle, Globe, Bookmark, Bell, Puzzle, RotateCcw } from 'lucide-react'
import { useJarvisMic } from '../hooks/useJarvisMic'

function base64ToBlobUrl(b64, mime = 'audio/mp3') {
  const byteChars = atob(b64)
  const byteNumbers = new Array(byteChars.length)
  for (let i = 0; i < byteChars.length; i++) byteNumbers[i] = byteChars.charCodeAt(i)
  return URL.createObjectURL(new Blob([new Uint8Array(byteNumbers)], { type: mime }))
}

const QUICK_COMMANDS = [
  { label: 'Daily Briefing', cmd: 'Give me a quick status briefing with the current time in IST and my alarm status.' },
  { label: 'Time IST', cmd: 'What is the current time in IST?' },
  { label: 'Alarm Status', cmd: 'Check my alarm status.' },
  { label: 'Stop SFX', cmd: 'Stop all sounds on Debian.' },
  { label: 'List Keys', cmd: 'List my MacroDeck keys.' },
]

function VoiceCompanion({ settings, logs, onRefreshLogs, onConversationReset }) {
  const wakeWord = settings.wake_word || 'jarvis'
  const convTimeoutSec = Math.max(5, parseInt(settings.conversation_timeout_sec || '25', 10))

  const [micOn, setMicOn] = useState(false)
  const [status, setStatus] = useState('idle')
  const [manualText, setManualText] = useState('')
  const [inConversation, setInConversation] = useState(false)
  const [pendingError, setPendingError] = useState(null)

  const audioRef = useRef(null)
  const audioUrlRef = useRef(null)
  const convTimerRef = useRef(null)
  const abortRef = useRef(null)
  const micOnRef = useRef(micOn)
  micOnRef.current = micOn

  const releaseAudio = () => {
    try { window.speechSynthesis?.cancel() } catch {}
    if (audioRef.current) {
      try {
        audioRef.current.onended = null
        audioRef.current.onerror = null
        audioRef.current.pause()
        audioRef.current.src = ''
      } catch {}
      audioRef.current = null
    }
    if (audioUrlRef.current) {
      try { URL.revokeObjectURL(audioUrlRef.current) } catch {}
      audioUrlRef.current = null
    }
  }

  const triggerCleanResetToListen = () => {
    releaseAudio()
    if (abortRef.current) {
      abortRef.current.abort()
      abortRef.current = null
    }
    if (convTimerRef.current) {
      clearTimeout(convTimerRef.current)
      convTimerRef.current = null
    }
    setInConversation(false)
    setPendingError(null)
    setManualText('')
    setStatus(micOnRef.current ? 'listening' : 'idle')
    if (onConversationReset) onConversationReset()
  }

  const resetConversationWindow = () => {
    setInConversation(true)
    if (convTimerRef.current) clearTimeout(convTimerRef.current)
    convTimerRef.current = setTimeout(() => {
      triggerCleanResetToListen()
    }, convTimeoutSec * 1000)
  }

  useEffect(() => {
    return () => {
      if (convTimerRef.current) clearTimeout(convTimerRef.current)
      if (abortRef.current) abortRef.current.abort()
      releaseAudio()
    }
  }, [])

  const stopSpeaking = () => {
    releaseAudio()
    setStatus((prev) => (prev === 'speaking' ? (micOnRef.current ? 'listening' : 'idle') : prev))
  }

  const handleCommand = async (text) => {
    if (!text.trim()) return
    stopSpeaking()
    setPendingError(null)
    if (abortRef.current) abortRef.current.abort()

    const controller = new AbortController()
    abortRef.current = controller
    const timeoutId = setTimeout(() => controller.abort(), 120000)

    setStatus('thinking')
    try {
      const resp = await fetch('/api/command', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text }),
        signal: controller.signal,
      })
      const data = await resp.json()
      resetConversationWindow()
      onRefreshLogs()

      if (data.audio_base64) {
        setStatus('speaking')
        releaseAudio()
        const blobUrl = base64ToBlobUrl(data.audio_base64, 'audio/mp3')
        audioUrlRef.current = blobUrl
        const audio = new Audio(blobUrl)
        audioRef.current = audio
        audio.onended = () => {
          releaseAudio()
          setStatus(micOnRef.current ? 'listening' : 'idle')
          resetConversationWindow()
        }
        audio.onerror = () => {
          releaseAudio()
          setStatus(micOnRef.current ? 'listening' : 'idle')
        }
        await audio.play().catch(() => {
          releaseAudio()
          setStatus(micOnRef.current ? 'listening' : 'idle')
        })
      } else if (data.reply && 'speechSynthesis' in window) {
        window.speechSynthesis.cancel()
        const utter = new SpeechSynthesisUtterance(data.reply)
        utter.lang = 'en-IN'
        utter.rate = 1.02
        setStatus('speaking')
        utter.onend = () => {
          setStatus(micOnRef.current ? 'listening' : 'idle')
          resetConversationWindow()
        }
        utter.onerror = () => setStatus(micOnRef.current ? 'listening' : 'idle')
        window.speechSynthesis.speak(utter)
      } else {
        setStatus(micOnRef.current ? 'listening' : 'idle')
      }
    } catch (err) {
      if (err.name !== 'AbortError') {
        setPendingError(`Connection error: ${err.message}`)
      }
      setStatus(micOnRef.current ? 'listening' : 'idle')
    } finally {
      clearTimeout(timeoutId)
      if (abortRef.current === controller) abortRef.current = null
    }
  }

  const paused = status === 'thinking' || status === 'speaking'
  const { interimText, supported, error } = useJarvisMic({
    wakeWord,
    enabled: micOn,
    paused,
    inConversation,
    isSpeaking: status === 'speaking',
    onInterrupt: stopSpeaking,
    onCommand: handleCommand,
  })

  const toggleMic = () => {
    const next = !micOn
    if (!next) {
      stopSpeaking()
      setInConversation(false)
      if (convTimerRef.current) clearTimeout(convTimerRef.current)
    }
    setMicOn(next)
    setStatus(next ? 'listening' : 'idle')
  }

  const submitManual = (e) => {
    e.preventDefault()
    if (!manualText.trim()) return
    handleCommand(manualText)
    setManualText('')
  }

  const latest = logs && logs.length > 0 ? logs[0] : null
  const ringColor =
    status === 'thinking'
      ? 'border-amber-400/80 text-amber-300'
      : status === 'speaking'
      ? 'border-emerald-400/80 text-emerald-300'
      : inConversation && micOn
      ? 'border-violet-400/80 text-violet-300'
      : micOn
      ? 'border-cyan-400/80 text-cyan-300'
      : 'border-cyan-500/25 text-zinc-400'

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
      <div className="lg:col-span-7 bg-[#0b1019] border border-cyan-500/20 rounded-2xl p-7 flex flex-col items-center">
        <button
          onClick={toggleMic}
          className={`relative w-44 h-44 rounded-full border-2 flex flex-col items-center justify-center transition-colors ${ringColor} bg-cyan-950/20`}
        >
          <span className={`absolute inset-2 rounded-full border border-dashed ${status === 'thinking' ? 'border-amber-400/60' : 'border-cyan-400/30'}`} />
          <span className="absolute inset-5 rounded-full border border-cyan-400/20" />
          {status === 'speaking' ? (
            <Volume2 className="w-10 h-10 text-emerald-400" />
          ) : status === 'thinking' ? (
            <Cpu className="w-10 h-10 text-amber-400" />
          ) : micOn ? (
            <Mic className={`w-10 h-10 ${inConversation ? 'text-violet-400' : 'text-cyan-400'}`} />
          ) : (
            <MicOff className="w-10 h-10 text-zinc-500" />
          )}
          <span className="mt-2.5 text-[10px] font-mono uppercase tracking-[0.25em] font-semibold">
            {status === 'idle' ? 'STANDBY' : status === 'listening' && inConversation ? 'ACTIVE CONV' : status.toUpperCase()}
          </span>
        </button>

        <div className="mt-4 flex flex-wrap items-center justify-center gap-2 text-[11px] font-mono">
          {inConversation ? (
            <span className="px-2.5 py-1 rounded-full bg-violet-500/15 border border-violet-500/30 text-violet-300 flex items-center gap-1.5">
              <MessageCircle className="w-3 h-3" /> Follow-up ({convTimeoutSec}s auto-reset)
            </span>
          ) : (
            <span className="text-zinc-400">
              Wake word: <span className="text-cyan-300 font-semibold">"{wakeWord}"</span>
            </span>
          )}
          <span className="px-2 py-0.5 rounded-full bg-zinc-900 border border-cyan-500/20 text-zinc-300">
            {settings.kokoro_voice || 'bm_george+hm_psi'}
          </span>
          <button
            onClick={triggerCleanResetToListen}
            className="px-2 py-0.5 rounded-full bg-zinc-900 border border-zinc-700 text-zinc-400 hover:text-cyan-300 flex items-center gap-1"
            title="Clear follow-up state and stay listening"
          >
            <RotateCcw className="w-3 h-3" /> Reset
          </button>
        </div>

        {status === 'speaking' && (
          <button
            onClick={stopSpeaking}
            className="mt-3 px-4 py-1.5 rounded-full bg-rose-600/80 hover:bg-rose-500 text-xs font-medium flex items-center gap-1.5"
          >
            <Square className="w-3 h-3 fill-current" /> Interrupt
          </button>
        )}

        {!supported && <p className="mt-2 text-xs text-rose-400">Use Chrome or Edge for Web Speech API.</p>}
        {(error || pendingError) && <p className="mt-2 text-xs text-rose-400">{pendingError || `Mic error: ${error}`}</p>}

        <div className="w-full mt-5 flex flex-wrap justify-center gap-2">
          {QUICK_COMMANDS.map((qc) => (
            <button
              key={qc.label}
              disabled={status === 'thinking'}
              onClick={() => handleCommand(qc.cmd)}
              className="px-3 py-1 rounded-lg bg-zinc-900 border border-cyan-500/20 hover:border-cyan-400/50 text-[11px] font-mono text-cyan-200 disabled:opacity-40 transition-colors"
            >
              {qc.label}
            </button>
          ))}
        </div>

        <div className="w-full mt-4 min-h-[4rem] bg-[#06090e] border border-cyan-500/20 rounded-xl px-4 py-3 text-sm text-zinc-300 flex items-center justify-center text-center">
          {interimText ? (
            <span className="italic text-cyan-300">"{interimText}..."</span>
          ) : latest ? (
            <div className="w-full text-left space-y-1">
              <div className="text-[11px] font-mono text-cyan-400/70">USER &gt; {latest.transcript}</div>
              <div className="text-zinc-100 font-medium leading-relaxed">{latest.response_text}</div>
              <div className="flex flex-wrap items-center gap-3 pt-1 text-[10px] font-mono text-zinc-500">
                {latest.matched_action && (
                  <span className="px-2 py-0.5 rounded bg-cyan-500/10 border border-cyan-500/25 text-cyan-300 flex items-center gap-1">
                    {latest.matched_action === 'web_search' && <Globe className="w-3 h-3" />}
                    {latest.matched_action === 'save_memory' && <Bookmark className="w-3 h-3" />}
                    {latest.matched_action.startsWith('alarm_') && <Bell className="w-3 h-3" />}
                    {!['web_search', 'save_memory'].includes(latest.matched_action) && !latest.matched_action.startsWith('alarm_') && <Puzzle className="w-3 h-3" />}
                    {latest.matched_action}
                  </span>
                )}
                {latest.model_name && <span>{latest.model_name}</span>}
                {latest.total_tokens > 0 && <span>{latest.total_tokens} tok ({latest.tokens_per_sec} tok/s)</span>}
                {latest.latency_ms && <span className="flex items-center gap-1"><Clock className="w-3 h-3" /> {latest.latency_ms}ms</span>}
              </div>
            </div>
          ) : (
            <span className="text-zinc-600 font-mono text-xs">AWAITING DIRECTIVE...</span>
          )}
        </div>

        <form onSubmit={submitManual} className="w-full mt-4 flex gap-2">
          <input
            type="text"
            value={manualText}
            onChange={(e) => setManualText(e.target.value)}
            placeholder="Enter directive..."
            className="flex-1 bg-[#06090e] border border-cyan-500/25 rounded-xl px-4 py-2.5 text-sm font-mono focus:outline-none focus:border-cyan-400"
          />
          <button
            type="submit"
            disabled={status === 'thinking'}
            className="px-4 py-2.5 bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 rounded-xl text-xs font-mono uppercase tracking-wider font-semibold flex items-center gap-2"
          >
            <Send className="w-3.5 h-3.5" /> Send
          </button>
        </form>
      </div>

      <div className="lg:col-span-5 bg-[#0b1019] border border-cyan-500/20 rounded-2xl p-5">
        <div className="flex items-center justify-between mb-3 pb-2 border-b border-cyan-500/15">
          <h2 className="text-xs font-mono uppercase tracking-widest text-cyan-300">
            Session Feed ({logs.length})
          </h2>
          <span className="text-[10px] font-mono text-zinc-500">PERSISTENT</span>
        </div>
        <div className="space-y-2.5 max-h-[430px] overflow-y-auto pr-1">
          {logs.length === 0 ? (
            <p className="text-xs font-mono text-zinc-600">No directives logged.</p>
          ) : (
            logs.map((log) => (
              <div key={log.id} className="p-3 rounded-xl bg-[#06090e] border border-zinc-800/90 text-xs space-y-1">
                <div className="text-cyan-300/80 font-mono text-[11px]">{log.transcript}</div>
                <div className="text-zinc-200">{log.response_text}</div>
                <div className="flex justify-between text-[10px] font-mono text-zinc-500 pt-1">
                  <span>{log.matched_action ? log.matched_action : (log.model_name || 'chat')}</span>
                  <span>{log.total_tokens ? `${log.total_tokens} tok • ` : ''}{log.latency_ms}ms</span>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  )
}

export default memo(VoiceCompanion)
