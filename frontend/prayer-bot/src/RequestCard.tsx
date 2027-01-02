import { useState } from 'react'
import { deleteRequest, setFollowed } from './api'
import type { PrayerRequest } from './api'
import { Prayed, PrayerScreen } from './PrayerScreen'
import { askToNotify } from './telegram'
import { UpdateText } from './UpdateList'

type Props = {
  request: PrayerRequest
  onEdit: () => void
  onUpdate: () => void
  onDeleted: () => void
  onUpdateDeleted: (updateId: number) => void
  onPrayed: () => void
  onFollowed: (followed: boolean) => void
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

/** One prayer request. Its owner can change it, and others can pray for it and follow it. */
export function RequestCard({
  request,
  onEdit,
  onUpdate,
  onDeleted,
  onUpdateDeleted,
  onPrayed,
  onFollowed,
}: Props) {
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

  async function handleFollow() {
    const followed = !request.followed
    setBusy(true)
    setError('')
    try {
      await setFollowed(request.id, followed)
      onFollowed(followed)
      if (followed) askToNotify()
    } catch (e) {
      setError((e as Error).message)
    }
    setBusy(false)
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
      {request.updates.length > 0 && (
        <div className="update">
          <UpdateText update={request.updates[0]} />
        </div>
      )}
      {error && <p role="alert">{error}</p>}
      <div className="links">
        {(request.description || request.updates.length > 0) && (
          <button className="link" onClick={() => setOpen(true)}>
            Read more
          </button>
        )}
        {!request.mine && (
          <button className="link" disabled={busy} onClick={handleFollow}>
            {request.followed ? 'Unfollow' : 'Follow'}
          </button>
        )}
      </div>
      {request.prayed && <Prayed />}
      {!request.mine && !request.prayed && (
        <button className="pray" onClick={() => setOpen(true)}>
          Pray for this
        </button>
      )}
      {open && (
        <PrayerScreen
          request={request}
          onPrayed={onPrayed}
          onUpdateDeleted={onUpdateDeleted}
          onClose={() => setOpen(false)}
        />
      )}
      {request.mine && !confirming && (
        <div className="actions">
          <button onClick={onUpdate}>Add update</button>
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
