import { useEffect, useRef, useState, useCallback } from 'react'

export function useJarvisMic({
  wakeWord = 'jarvis',
  enabled,
  paused,
  inConversation = false,
  isSpeaking = false,
  onInterrupt,
  onCommand,
}) {
  const [interimText, setInterimText] = useState('')
  const [supported, setSupported] = useState(true)
  const [error, setError] = useState(null)

  const recognitionRef = useRef(null)
  const restartingRef = useRef(false)
  const restartTimerRef = useRef(null)
  const retryCountRef = useRef(0)
  const watchdogRef = useRef(null)
  const lastActivityRef = useRef(Date.now())

  const enabledRef = useRef(enabled)
  const pausedRef = useRef(paused)
  const inConvRef = useRef(inConversation)
  const speakingRef = useRef(isSpeaking)
  const onCommandRef = useRef(onCommand)
  const onInterruptRef = useRef(onInterrupt)
  const wakeWordRef = useRef(wakeWord)

  enabledRef.current = enabled
  pausedRef.current = paused
  inConvRef.current = inConversation
  speakingRef.current = isSpeaking
  onCommandRef.current = onCommand
  onInterruptRef.current = onInterrupt
  wakeWordRef.current = wakeWord

  const matchesWakeWord = (text) => {
    const w = (wakeWordRef.current || 'jarvis').toLowerCase().trim()
    const escaped = w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    if (new RegExp(`\\b${escaped}\\b`, 'i').test(text)) return true
    if (w === 'jarvis') {
      return /\b(jervis|jarv|jarves|javis|garvis|jarviss|hey jarv)\b/i.test(text)
    }
    return false
  }

  const cleanup = useCallback(() => {
    if (restartTimerRef.current) {
      clearTimeout(restartTimerRef.current)
      restartTimerRef.current = null
    }
    if (watchdogRef.current) {
      clearInterval(watchdogRef.current)
      watchdogRef.current = null
    }
    if (recognitionRef.current) {
      const old = recognitionRef.current
      recognitionRef.current = null
      try {
        old.onstart = null
        old.onend = null
        old.onerror = null
        old.onresult = null
        old.abort()
      } catch {}
    }
    restartingRef.current = false
  }, [])

  const startRecognition = useCallback(() => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition
    if (!SpeechRecognition) {
      setSupported(false)
      return
    }
    if (recognitionRef.current) return

    const rec = new SpeechRecognition()
    rec.continuous = true
    rec.interimResults = true
    rec.maxAlternatives = 3
    rec.lang = 'en-IN'

    rec.onstart = () => {
      retryCountRef.current = 0
      lastActivityRef.current = Date.now()
      setError(null)
    }

    rec.onresult = (event) => {
      lastActivityRef.current = Date.now()
      let interim = ''
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const res = event.results[i]
        let chosen = (res[0]?.transcript || '').trim()
        for (let a = 1; a < res.length; a++) {
          const alt = (res[a]?.transcript || '').trim()
          if (matchesWakeWord(alt)) {
            chosen = alt
            break
          }
        }
        if (!chosen) continue

        if (speakingRef.current && chosen.length >= 2) {
          onInterruptRef.current?.()
        }

        if (pausedRef.current && !speakingRef.current) continue

        if (res.isFinal) {
          setInterimText('')
          if (matchesWakeWord(chosen) || inConvRef.current) {
            onCommandRef.current?.(chosen)
          }
        } else {
          interim += chosen + ' '
        }
      }
      setInterimText(interim.trim())
    }

    rec.onerror = (e) => {
      if (e.error === 'no-speech' || e.error === 'aborted') return
      setError(e.error)
    }

    rec.onend = () => {
      if (!enabledRef.current || restartingRef.current || recognitionRef.current !== rec) return
      restartingRef.current = true
      const delay = Math.min(2500, 400 * Math.pow(1.5, retryCountRef.current))
      retryCountRef.current += 1
      if (restartTimerRef.current) clearTimeout(restartTimerRef.current)
      restartTimerRef.current = setTimeout(() => {
        restartTimerRef.current = null
        restartingRef.current = false
        if (enabledRef.current && recognitionRef.current === rec) {
          try {
            rec.start()
          } catch {
            cleanup()
            if (enabledRef.current) startRecognition()
          }
        }
      }, delay)
    }

    recognitionRef.current = rec
    try {
      rec.start()
    } catch {
      recognitionRef.current = null
    }

    if (watchdogRef.current) clearInterval(watchdogRef.current)
    watchdogRef.current = setInterval(() => {
      if (enabledRef.current && Date.now() - lastActivityRef.current > 45000 && !pausedRef.current) {
        lastActivityRef.current = Date.now()
        cleanup()
        if (enabledRef.current) startRecognition()
      }
    }, 15000)
  }, [cleanup])

  useEffect(() => {
    if (enabled) startRecognition()
    else {
      cleanup()
      setInterimText('')
    }
    return cleanup
  }, [enabled, startRecognition, cleanup])

  return { interimText, supported, error }
}
