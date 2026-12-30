import { useState } from 'react'
import { deleteRequest } from './api'
import type { PrayerRequest } from './api'
import { Prayed, PrayerScreen } from './PrayerScreen'

type Props = {
  request: PrayerRequest
  onEdit: () => void
  onDeleted: () => void
  onPrayed: () => void
}

/** Who asked and, on the user's own requests, who can see it. */
function describe({ mine, visibility, name, groups }: PrayerRequest) {
  const who = name ?? 'Anonymous'
  if (!mine) return who
  if (visibility === 'public') return `${who} (you), visible to everyone`
  // A request loses its groups when they are deleted or the user leaves them.
  if (visibility === 'only_me' || !groups.length) return 'Only me'
  return `${who} (you), visible to ${groups.map((group) => group.name).join(', ')}`
}

/** One prayer request. Its owner gets Edit and Delete buttons, and others can pray for it. */
export function RequestCard({ request, onEdit, onDeleted, onPrayed }: Props) {
  /** Deleting can't be undone, so it takes a second tap. */
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  /** Whether the request is open on its own screen. */
  const [open, setOpen] = useState(false)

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

  return (
    <li className="card">
      <p>{request.text}</p>
      <p className="hint">
        {describe(request)}
        {' · '}
        <time dateTime={request.created_at}>
          {new Date(request.created_at).toLocaleDateString()}
        </time>
      </p>
      {!!request.prayer_count && (
        <p className="hint">
          {request.prayer_count === 1 ? '1 person' : `${request.prayer_count} people`} prayed
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      {request.description && (
        <button className="link" onClick={() => setOpen(true)}>
          Read more
        </button>
      )}
      {request.prayed && <Prayed />}
      {!request.mine && !request.prayed && (
        <button className="pray" onClick={() => setOpen(true)}>
          Pray for this
        </button>
      )}
      {open && (
        <PrayerScreen request={request} onPrayed={onPrayed} onClose={() => setOpen(false)} />
      )}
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
