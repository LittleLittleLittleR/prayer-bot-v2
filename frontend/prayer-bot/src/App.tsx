import { useEffect, useState } from 'react'
import { listRequests } from './api'
import type { PrayerRequest, Tab } from './api'
import { RequestCard } from './RequestCard'
import { RequestForm } from './RequestForm'
import { telegram } from './telegram'
import './App.css'

function App() {
  const [tab, setTab] = useState<Tab>('mine')
  /** Going up by one loads the list again. */
  const [loadCount, setLoadCount] = useState(0)
  /** null while the list is loading. */
  const [requests, setRequests] = useState<PrayerRequest[] | null>(null)
  const [error, setError] = useState('')
  /** What the form is open for: a new request, an existing one, or null if closed. */
  const [editing, setEditing] = useState<'new' | PrayerRequest | null>(null)

  useEffect(() => telegram?.ready(), [])

  useEffect(() => {
    if (!telegram?.initData) return
    let current = true // false once a newer load has started
    listRequests(tab).then(
      (loaded) => current && setRequests(loaded),
      (e: Error) => current && setError(e.message),
    )
    return () => {
      current = false
    }
  }, [tab, loadCount])

  /** Loads the list again without closing an open form. */
  function reload() {
    setError('')
    setLoadCount((count) => count + 1)
  }

  /** Kept in the list, so it is still there after the form was open. */
  function markPrayed(id: number) {
    setRequests(
      (list) => list?.map((r) => (r.id === id ? { ...r, prayed: true } : r)) ?? null,
    )
  }

  function show(nextTab: Tab) {
    setTab(nextTab)
    setRequests(null)
    setEditing(null)
    reload()
  }

  if (!telegram?.initData) {
    return (
      <main>
        <h1>Prayer requests</h1>
        <p className="hint">Please open this page from the prayer bot in Telegram.</p>
      </main>
    )
  }

  // The form takes over the page, so nothing else can close it and lose typed text.
  if (editing) {
    return (
      <main>
        <h1>{editing === 'new' ? 'New prayer request' : 'Edit prayer request'}</h1>
        <RequestForm
          request={editing === 'new' ? undefined : editing}
          onSaved={() => show(editing === 'new' ? 'mine' : tab)}
          onCancel={() => setEditing(null)}
        />
      </main>
    )
  }

  return (
    <main>
      <h1>Prayer requests</h1>
      <nav>
        <button aria-pressed={tab === 'mine'} onClick={() => show('mine')}>
          Mine
        </button>
        <button aria-pressed={tab === 'public'} onClick={() => show('public')}>
          Everyone
        </button>
      </nav>
      <button className="primary wide" onClick={() => setEditing('new')}>
        Add prayer request
      </button>

      {error && (
        <div className="actions">
          <p role="alert">{error}</p>
          <button onClick={reload}>Try again</button>
        </div>
      )}
      {!requests && !error && <p className="hint">Loading…</p>}
      {requests?.length === 0 && (
        <p className="hint">
          {tab === 'mine'
            ? 'Nothing here yet. Add your first prayer request.'
            : 'Nobody has shared a prayer request yet.'}
        </p>
      )}
      <ul>
        {requests?.map((request) => (
          <RequestCard
            key={request.id}
            request={request}
            onEdit={() => setEditing(request)}
            onDeleted={reload}
            onPrayed={() => markPrayed(request.id)}
          />
        ))}
      </ul>
    </main>
  )
}

export default App
