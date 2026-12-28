import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { addRequest, listRequests } from './api'
import type { PrayerRequest } from './api'
import { telegram } from './telegram'
import './App.css'

const MAX_LENGTH = 1000

function App() {
  /** null until the first load has finished. */
  const [requests, setRequests] = useState<PrayerRequest[] | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [adding, setAdding] = useState(false)
  const [text, setText] = useState('')

  useEffect(() => {
    if (!telegram?.initData) return
    telegram.ready()
    listRequests().then(setRequests, (e: Error) => setError(e.message))
  }, [])

  async function handleAdd(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const added = await addRequest(text)
      setRequests((current) => [added, ...(current ?? [])])
      setText('')
      setAdding(false)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  if (!telegram?.initData) {
    return (
      <main>
        <h1>Prayer requests</h1>
        <p className="hint">Please open this page from the prayer bot in Telegram.</p>
      </main>
    )
  }

  return (
    <main>
      <h1>My prayer requests</h1>
      {error && <p role="alert">{error}</p>}

      {requests && !adding && (
        <button className="primary" onClick={() => setAdding(true)}>
          Add prayer request
        </button>
      )}
      {adding && (
        <form onSubmit={handleAdd}>
          <label htmlFor="text">What would you like prayer for?</label>
          <textarea
            id="text"
            rows={4}
            maxLength={MAX_LENGTH}
            value={text}
            onChange={(e) => setText(e.target.value)}
            autoFocus
          />
          <div className="actions">
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                setError('')
                setAdding(false)
              }}
            >
              Cancel
            </button>
            <button className="primary" disabled={busy || !text.trim()}>
              Save
            </button>
          </div>
        </form>
      )}

      {!requests && !error && <p className="hint">Loading…</p>}
      {requests?.length === 0 && !adding && (
        <p className="hint">Nothing here yet. Add your first prayer request.</p>
      )}
      <ul>
        {requests?.map((request) => (
          <li key={request.id}>
            <p>{request.text}</p>
            <time dateTime={request.created_at}>
              {new Date(request.created_at).toLocaleDateString()}
            </time>
          </li>
        ))}
      </ul>
    </main>
  )
}

export default App
