import { useState } from 'react'
import { deleteRequest } from './api'
import type { PrayerRequest } from './api'

type Props = {
  request: PrayerRequest
  onEdit: () => void
  onDeleted: () => void
}

/** One prayer request. Its owner also gets Edit and Delete buttons. */
export function RequestCard({ request, onEdit, onDeleted }: Props) {
  /** Deleting can't be undone, so it takes a second tap. */
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function handleDelete() {
    setBusy(true)
    setError('')
    try {
      await deleteRequest(request.id)
      onDeleted()
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }

  const who = request.visibility === 'only_me' ? 'Only me' : (request.name ?? 'Anonymous')
  return (
    <li className="card">
      <p>{request.text}</p>
      <p className="hint">
        {who}
        {request.visibility === 'public' && request.mine && ' (you), visible to everyone'}
        {' · '}
        <time dateTime={request.created_at}>
          {new Date(request.created_at).toLocaleDateString()}
        </time>
      </p>
      {error && <p role="alert">{error}</p>}
      {request.mine && !confirming && (
        <div className="actions">
          <button onClick={onEdit}>Edit</button>
          <button onClick={() => setConfirming(true)}>Delete</button>
        </div>
      )}
      {confirming && (
        <div className="actions">
          <button disabled={busy} onClick={() => setConfirming(false)}>
            Keep
          </button>
          <button className="danger" disabled={busy} onClick={handleDelete}>
            Yes, delete
          </button>
        </div>
      )}
    </li>
  )
}
