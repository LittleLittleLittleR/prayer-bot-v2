import { useEffect, useRef, useState } from 'react'
import { sendPrayer } from './api'
import type { PrayerRequest } from './api'

type Props = {
  request: PrayerRequest
  onPrayed: () => void
  onClose: () => void
}

/** One request on a screen of its own, to read it in full and pray for it. */
export function PrayerScreen({ request, onPrayed, onClose }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const canPray = !request.mine && !request.prayed

  // A modal dialog keeps the list, and the place in it, underneath.
  useEffect(() => dialog.current?.showModal(), [])

  /** Closing the dialog also puts the keyboard focus back, then calls onClose. */
  function close() {
    dialog.current?.close()
  }

  async function handlePray() {
    setBusy(true)
    setError('')
    try {
      await sendPrayer(request.id)
      onPrayed()
      close()
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }

  return (
    <dialog
      ref={dialog}
      className="screen"
      aria-label="Prayer request"
      onCancel={(e) => busy && e.preventDefault()} // stays open to show any error
      onClose={onClose}
    >
      <div className="words" tabIndex={0}>
        {canPray && <p className="hint">Take a moment to pray</p>}
        <p className="title">{request.text}</p>
        {request.description && <p>{request.description}</p>}
      </div>
      {error && <p role="alert">{error}</p>}
      {request.prayed && <Prayed />}
      {canPray && (
        <button className="pray" disabled={busy} onClick={handlePray}>
          I prayed
        </button>
      )}
      <button className="wide" disabled={busy} onClick={close}>
        {canPray ? 'Not now' : 'Close'}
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
