import { useEffect, useRef, useState } from 'react'
import { MAX_SECONDS, startRecorder } from './voice'
import type { Recorder } from './voice'
import { useIsOpen } from './useIsOpen'

/** A finished recording: the file to send, and an address to play it from. */
export type Voice = { file: Blob; url: string }

type Props = {
  /** The unsent recording. The screen keeps it, so that going back doesn't lose it. */
  voice: Voice | null
  onChange: (voice: Voice | null) => void
  /** Whether the recording is being sent. */
  busy: boolean
  onSend: () => void
}

/** Record, listen back, then send or record again. */
export function VoiceRecorder({ voice, onChange, busy, onSend }: Props) {
  const recorder = useRef<Recorder>(null)
  const isOpen = useIsOpen()
  const [step, setStep] = useState<'ready' | 'waiting' | 'recording'>('ready')
  const [seconds, setSeconds] = useState(0)
  const [error, setError] = useState('')

  // Leaving the screen or the app turns the microphone off. After leaving only the app,
  // what was recorded so far is still there.
  useEffect(() => {
    const stop = () => recorder.current?.stop()
    const stopIfHidden = () => document.hidden && stop()
    document.addEventListener('visibilitychange', stopIfHidden)
    return () => {
      document.removeEventListener('visibilitychange', stopIfHidden)
      stop()
    }
  }, [])

  useEffect(() => {
    if (step !== 'recording') return
    const started = Date.now()
    const timer = setInterval(() => {
      const passed = Math.floor((Date.now() - started) / 1000)
      setSeconds(Math.min(passed, MAX_SECONDS))
      if (passed >= MAX_SECONDS) recorder.current?.stop()
    }, 200)
    return () => clearInterval(timer)
  }, [step])

  async function record() {
    setStep('waiting')
    setError('')
    setSeconds(0)
    try {
      // Loaded only now, so that it doesn't slow down opening the app, but before
      // recording, so that nobody records something that can't be sent.
      const { toVoiceFile } = await import('./voiceFile').catch(() => {
        throw new Error('Recording could not be loaded. Please reopen the app.')
      })
      const current = await startRecorder()
      recorder.current = current
      // The user may have left while the device asked about the microphone.
      if (!isOpen.current) return current.stop()
      onChange(null)
      setStep('recording')
      const recording = await current.finished
      if (!isOpen.current) return
      setStep('waiting')
      const file = await toVoiceFile(recording).catch(() => {
        throw new Error('That recording did not work. Please try again.')
      })
      if (!isOpen.current) return
      // Some devices can record a format, but not play the file made from it.
      const playable = new Audio().canPlayType(file.type) ? file : recording
      onChange({ file, url: URL.createObjectURL(playable) })
      setStep('ready')
    } catch (e) {
      setError((e as Error).message)
      setStep('ready')
    }
  }

  return (
    <div className="recorder">
      {error && <p role="alert">{error}</p>}
      {step === 'recording' && (
        <p className="timer">
          <span className="dot" aria-hidden="true" />
          Recording {clock(seconds)} <span className="hint">of {clock(MAX_SECONDS)}</span>
        </p>
      )}
      {voice && <audio controls src={voice.url} aria-label="Your recording" />}
      <p className="hint small">
        Sent without your name, but they may know your voice.
      </p>
      {step === 'recording' ? (
        <button className="pray" onClick={() => recorder.current?.stop()}>
          Stop
        </button>
      ) : voice ? (
        <>
          <button className="pray" disabled={busy || step === 'waiting'} onClick={onSend}>
            Send prayer
          </button>
          <button
            className="wide"
            disabled={busy || step === 'waiting'}
            onClick={record}
          >
            Record again
          </button>
        </>
      ) : (
        <button className="pray" disabled={step === 'waiting'} onClick={record}>
          Start recording
        </button>
      )}
    </div>
  )
}

/** For example 75 becomes "1:15". */
function clock(seconds: number) {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}
