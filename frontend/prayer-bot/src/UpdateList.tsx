import { useState } from 'react'
import { deleteUpdate } from './api'
import type { PrayerRequest, RequestUpdate } from './api'

type Props = {
  request: PrayerRequest
  onDeleted: (updateId: number) => void
}

/** The updates on a request, newest first. The requester can delete each one. */
export function UpdateList({ request, onDeleted }: Props) {
  /** The update that a second tap deletes, because deleting can't be undone. */
  const [confirming, setConfirming] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function handleDelete(id: number) {
    setBusy(true)
    setError('')
    try {
      await deleteUpdate(request.id, id)
      onDeleted(id)
    } catch (e) {
      setError((e as Error).message)
    }
    setBusy(false)
    setConfirming(null)
  }

  if (!request.updates.length) return null
  return (
    <section>
      <h2>Updates</h2>
      {error && <p role="alert">{error}</p>}
      {request.updates.map((update) => (
        <div className="update" key={update.id}>
          <UpdateText update={update} />
          {request.mine && (
            <div className="actions">
              {confirming === update.id ? (
                <>
                  <button disabled={busy} onClick={() => setConfirming(null)}>
                    Keep
                  </button>
                  <button
                    className="danger"
                    disabled={busy}
                    onClick={() => handleDelete(update.id)}
                  >
                    Yes, delete
                  </button>
                </>
              ) : (
                <button disabled={busy} onClick={() => setConfirming(update.id)}>
                  Delete update
                </button>
              )}
            </div>
          )}
        </div>
      ))}
    </section>
  )
}

/** One update, under the day it was posted. */
export function UpdateText({ update }: { update: RequestUpdate }) {
  return (
    <>
      <p className="hint">
        Update{' · '}
        <time dateTime={update.created_at}>
          {new Date(update.created_at).toLocaleDateString()}
        </time>
      </p>
      <p>{update.text}</p>
    </>
  )
}
