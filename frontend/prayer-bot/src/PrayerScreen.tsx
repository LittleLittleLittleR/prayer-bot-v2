import { useEffect, useRef, useState } from 'react'
import { AlreadyCounted, sendPrayer } from './api'
import type { PrayerRequest } from './api'
import { confirmClosing } from './telegram'
import { UpdateList } from './UpdateList'
import { VoiceRecorder } from './VoiceRecorder'
import type { Voice } from './VoiceRecorder'

const MAX_LENGTH = 2000

type Props = {
  request: PrayerRequest
  onPrayed: () => void
  onUpdateDeleted: (updateId: number) => void
  onClose: () => void
}

/** One request on a screen of its own, to read it in full and pray for it. */
export function PrayerScreen({ request, onPrayed, onUpdateDeleted, onClose }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  /** What the user is doing. "choosing" shows the "I prayed" button. */
  const [mode, setMode] = useState<'choosing' | 'writing' | 'recording'>('choosing')
  const [menuOpen, setMenuOpen] = useState(false)
  const [text, setText] = useState('')
  const [voice, setVoice] = useState<Voice | null>(null)
  /** Whether a prayer is being sent. The ref is for onClose, which needs it at once. */
  const sending = useRef(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const canPray = !request.mine && !request.prayed

  // A modal dialog keeps the list, and the place in it, underneath.
  useEffect(() => dialog.current?.showModal(), [])

  const unsent = canPray && (!!text.trim() || !!voice)
  useEffect(() => {
    if (!unsent) return
    confirmClosing(true)
    return () => confirmClosing(false)
  }, [unsent])

  useEffect(() => () => void (voice && URL.revokeObjectURL(voice.url)), [voice])

  /** Closing the dialog also puts the keyboard focus back, then calls onClose. */
  function close() {
    dialog.current?.close()
  }

  async function handleSend(prayer?: string | Blob) {
    sending.current = true
    setBusy(true)
    setError('')
    try {
      await sendPrayer(request.id, prayer)
      sending.current = false
      onPrayed()
      close()
    } catch (e) {
      sending.current = false
      setBusy(false)
      if (e instanceof AlreadyCounted) {
        onPrayed()
        setMode('choosing')
      }
      setError((e as Error).message)
    }
  }

  function switchTo(next: typeof mode) {
    setMode(next)
    setMenuOpen(false)
    setError('')
  }

  return (
    <dialog
      ref={dialog}
      className="screen"
      aria-label="Prayer request"
      onCancel={(e) => {
        // Escape, or Back on Android, undoes one step. While busy it does nothing, to
        // show any error.
        if (!busy && !menuOpen && mode === 'choosing') return
        e.preventDefault()
        if (!busy) switchTo('choosing')
      }}
      // Browsers let a repeated Escape through, so open again to show any error.
      onClose={() => (sending.current ? dialog.current?.showModal() : onClose())}
      onClick={() => setMenuOpen(false)} // a tap anywhere else closes the menu
    >
      <div className="words" tabIndex={0}>
        {canPray && <p className="hint">Take a moment to pray</p>}
        <p className="title">{request.text}</p>
        {request.description && <p>{request.description}</p>}
        <UpdateList request={request} onDeleted={onUpdateDeleted} />
      </div>
      {error && <p role="alert">{error}</p>}
      {request.prayed && <Prayed />}
      {canPray && mode === 'choosing' && (
        <div className="split">
          <button
            className="pray"
            disabled={busy}
            onClick={() => handleSend()}
          >
            I prayed
          </button>
          <button
            className="pray arrow"
            aria-label="More ways to pray"
            aria-expanded={menuOpen}
            disabled={busy}
            onClick={(e) => {
              e.stopPropagation()
              setMenuOpen(!menuOpen)
            }}
          >
            <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
              <path d="M6 15l6-6 6 6" />
            </svg>
          </button>
          {menuOpen && (
            <div className="menu">
              <button onClick={() => switchTo('writing')}>Write a prayer</button>
              <button onClick={() => switchTo('recording')}>Record a prayer</button>
            </div>
          )}
        </div>
      )}
      {canPray && mode === 'choosing' && (
        <p className="hint small">Tap the arrow to send a written or voice prayer.</p>
      )}
      {canPray && mode === 'writing' && (
        <>
          <label htmlFor="prayer">Your prayer, sent without your name</label>
          <textarea
            id="prayer"
            rows={4}
            maxLength={MAX_LENGTH}
            disabled={busy}
            value={text}
            onChange={(e) => setText(e.target.value)}
            autoFocus
          />
          <button
            className="pray"
            disabled={busy || !text.trim()}
            onClick={() => handleSend(text.trim())}
          >
            Send prayer
          </button>
        </>
      )}
      {canPray && mode === 'recording' && (
        <VoiceRecorder
          voice={voice}
          onChange={setVoice}
          busy={busy}
          onSend={() => handleSend(voice?.file)}
        />
      )}
      <button
        className="wide"
        disabled={busy}
        onClick={mode === 'choosing' ? close : () => switchTo('choosing')}
      >
        {mode !== 'choosing' ? 'Back' : canPray ? 'Not now' : 'Close'}
      </button>
    </dialog>
  )
}

/** Takes the place of the button once the user has prayed. */
export function Prayed() {
  return (
    <p className="pray done">
      <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
        <path d="M5 13l5 5L20 7" />
      </svg>
      I Prayed!
    </p>
  )
}
