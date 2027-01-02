import { useEffect, useState } from 'react'
import { listRequests } from './api'
import type { Group, PrayerRequest, Source } from './api'
import { GroupList } from './GroupList'
import { GroupMembers } from './GroupMembers'
import { RequestCard } from './RequestCard'
import { RequestForm } from './RequestForm'
import { openGuide, telegram } from './telegram'
import { UpdateForm } from './UpdateForm'
import './App.css'

type Tab = 'mine' | 'groups' | 'followed' | 'public'

const EMPTY = {
  mine: 'Nothing here yet. Add your first prayer request.',
  groups: 'Nothing shared with this group yet.',
  followed: 'Nothing here yet. Tap Follow under a request to hear how it goes.',
  public: 'Nobody has shared a prayer request yet.',
}

function App() {
  const [tab, setTab] = useState<Tab>('mine')
  /** The group that is open in the Groups tab, or null for the list of groups. */
  const [group, setGroup] = useState<Group | null>(null)
  /** Going up by one loads the list again. */
  const [loadCount, setLoadCount] = useState(0)
  /** null while the list is loading. */
  const [requests, setRequests] = useState<PrayerRequest[] | null>(null)
  const [error, setError] = useState('')
  /** What the form is open for: a new request, an existing one, or null if closed. */
  const [editing, setEditing] = useState<'new' | PrayerRequest | null>(null)
  /** The request that the user is writing an update on, or null. */
  const [updating, setUpdating] = useState<PrayerRequest | null>(null)

  /** Which requests are on screen, or null on the list of groups. */
  const source: Source | null = tab === 'groups' ? (group?.id ?? null) : tab

  useEffect(() => telegram?.ready(), [])

  useEffect(() => {
    if (!telegram?.initData || source === null) return
    let current = true // false once a newer load has started
    listRequests(source).then(
      (loaded) => current && setRequests(loaded),
      (e: Error) => current && setError(e.message),
    )
    return () => {
      current = false
    }
  }, [source, loadCount])

  /** Loads the list again without closing an open form. */
  function reload() {
    setError('')
    setLoadCount((count) => count + 1)
  }

  /** Kept in the list, so it is still there after the form was open. */
  function change(id: number, changes: Partial<PrayerRequest>) {
    setRequests(
      (list) => list?.map((r) => (r.id === id ? { ...r, ...changes } : r)) ?? null,
    )
  }

  function show(nextTab: Tab, nextGroup: Group | null = null) {
    setTab(nextTab)
    setGroup(nextGroup)
    setRequests(null)
    setEditing(null)
    setUpdating(null)
    reload()
  }

  if (!telegram?.initData) {
    return (
      <main>
        <h1>Prayer requests</h1>
        <p className="hint">Please open this page from the prayer bot in Telegram.</p>
        <p>
          <a className="guide" href="/guide.html">
            See how the bot works
          </a>
        </p>
      </main>
    )
  }

  // A form takes over the page, so nothing else can close it and lose typed text.
  if (editing) {
    return (
      <main>
        <h1>{editing === 'new' ? 'New prayer request' : 'Edit prayer request'}</h1>
        <RequestForm
          request={editing === 'new' ? undefined : editing}
          group={group ?? undefined}
          onSaved={() => (editing === 'new' && !group ? show('mine') : show(tab, group))}
          onCancel={() => setEditing(null)}
        />
      </main>
    )
  }

  if (updating) {
    return (
      <main>
        <h1>New update</h1>
        <UpdateForm
          request={updating}
          onSaved={() => show(tab, group)}
          onCancel={() => setUpdating(null)}
        />
      </main>
    )
  }

  return (
    <main>
      <div className="heading">
        <h1>{group?.name ?? 'Prayer requests'}</h1>
        {tab === 'mine' && (
          <button className="link" onClick={openGuide}>
            How it works
          </button>
        )}
      </div>
      <nav>
        <button aria-pressed={tab === 'mine'} onClick={() => show('mine')}>
          Mine
        </button>
        <button aria-pressed={tab === 'groups'} onClick={() => show('groups')}>
          Groups
        </button>
        <button aria-pressed={tab === 'followed'} onClick={() => show('followed')}>
          Following
        </button>
        <button aria-pressed={tab === 'public'} onClick={() => show('public')}>
          Everyone
        </button>
      </nav>
      {source === null ? (
        <GroupList key={loadCount} onOpen={(opened) => show('groups', opened)} />
      ) : (
        <button className="primary wide" onClick={() => setEditing('new')}>
          Add prayer request
        </button>
      )}
      {group && (
        <GroupMembers
          key={group.id}
          group={group}
          onLeft={() => show('groups')}
          onMemberRemoved={reload}
        />
      )}

      {error && (
        <div className="actions">
          <p role="alert">{error}</p>
          <button onClick={reload}>Try again</button>
        </div>
      )}
      {source !== null && !requests && !error && <p className="hint">Loading…</p>}
      {requests?.length === 0 && <p className="hint">{EMPTY[tab]}</p>}
      <ul>
        {requests?.map((request) => (
          <RequestCard
            key={request.id}
            request={request}
            onEdit={() => setEditing(request)}
            onUpdate={() => setUpdating(request)}
            onDeleted={reload}
            onUpdateDeleted={(id) =>
              change(request.id, { updates: request.updates.filter((u) => u.id !== id) })
            }
            onPrayed={() => change(request.id, { prayed: true })}
            onFollowed={(followed) => change(request.id, { followed })}
          />
        ))}
      </ul>
    </main>
  )
}

export default App
