import { useCallback, useEffect, useRef, useState } from 'react'

// The browser's Web Speech API has no built-in TypeScript types, so describe the small part we use.
type RecognitionEvent = {
  resultIndex: number
  results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }>
}
type Recognition = {
  continuous: boolean
  interimResults: boolean
  lang: string
  onresult: ((event: RecognitionEvent) => void) | null
  onerror: ((event: { error: string }) => void) | null
  onend: (() => void) | null
  start(): void
  stop(): void
}
type RecognitionCtor = new () => Recognition

function getCtor(): RecognitionCtor | undefined {
  const w = window as unknown as {
    SpeechRecognition?: RecognitionCtor
    webkitSpeechRecognition?: RecognitionCtor
  }
  return w.SpeechRecognition ?? w.webkitSpeechRecognition
}

/**
 * Dictation through the browser's own speech recognition: free, nothing to host. Chrome sends the
 * audio to Google to transcribe it; Firefox has no support, so `supported` is false there.
 * `onText` receives each finished phrase.
 */
export function useSpeechRecognition(onText: (text: string) => void) {
  const supported = typeof window !== 'undefined' && getCtor() !== undefined
  const [listening, setListening] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const recognition = useRef<Recognition | null>(null)
  // Keep the newest callback without restarting the microphone when it changes.
  const callback = useRef(onText)
  useEffect(() => {
    callback.current = onText
  })

  const stop = useCallback(() => recognition.current?.stop(), [])

  const start = useCallback(() => {
    const Ctor = getCtor()
    if (!Ctor) return
    const rec = new Ctor()
    rec.continuous = true // keep listening across pauses: people dictate several expenses at once
    rec.interimResults = false
    rec.lang = navigator.language || 'en-IN'
    rec.onresult = (event) => {
      for (let i = event.resultIndex; i < event.results.length; i++) {
        if (event.results[i].isFinal) callback.current(event.results[i][0].transcript.trim())
      }
    }
    rec.onerror = (event) => {
      setError(
        event.error === 'not-allowed'
          ? 'Microphone access was blocked. Allow it in the browser and try again.'
          : event.error === 'no-speech'
            ? 'Did not hear anything. Try again.'
            : `Voice input failed (${event.error}).`,
      )
    }
    rec.onend = () => setListening(false)
    setError(null)
    recognition.current = rec
    rec.start()
    setListening(true)
  }, [])

  // Release the microphone if the component goes away mid-dictation.
  useEffect(() => () => recognition.current?.stop(), [])

  return { supported, listening, error, start, stop }
}
