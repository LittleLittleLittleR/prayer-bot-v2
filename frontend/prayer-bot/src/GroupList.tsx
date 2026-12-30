import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { countMembers, createGroup, listGroups } from './api'
import type { Group } from './api'
import { useIsOpen } from './useIsOpen'

type Props = { onOpen: (group: Group) => void }

/** The user's groups, and a way to create one. */
export function GroupList({ onOpen }: Props) {
  /** null while the list is loading. */
  const [groups, setGroups] = useState<Group[] | null>(null)
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    listGroups().then(setGroups, (e: Error) => setError(e.message))
  }, [])

  if (creating) {
    return <NewGroup onCreated={onOpen} onCancel={() => setCreating(false)} />
  }
  return (
    <>
      <button className="primary wide" onClick={() => setCreating(true)}>
        New group
      </button>
      {error && <p role="alert">{error}</p>}
      {!groups && !error && <p className="hint">Loading…</p>}
      {groups?.length === 0 && (
        <p className="hint">You are not in a group yet. Start one, or ask to be added.</p>
      )}
      <ul>
        {groups?.map((group) => (
          <li key={group.id}>
            <button className="card group" onClick={() => onOpen(group)}>
              <span>{group.name}</span>
              <span className="hint">{countMembers(group.member_count)}</span>
            </button>
          </li>
        ))}
      </ul>
    </>
  )
}

type NewGroupProps = {
  onCreated: (group: Group) => void
  onCancel: () => void
}

/** Asks for a new group's name. */
function NewGroup({ onCreated, onCancel }: NewGroupProps) {
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const isOpen = useIsOpen()

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const group = await createGroup(name)
      if (isOpen.current) onCreated(group)
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }

  return (
    <form className="card" onSubmit={handleSubmit}>
      <label htmlFor="name">Group name</label>
      <input
        id="name"
        maxLength={50}
        autoComplete="off"
        disabled={busy}
        value={name}
        onChange={(e) => setName(e.target.value)}
        autoFocus
      />
      {error && <p role="alert">{error}</p>}
      <div className="actions">
        <button type="button" disabled={busy} onClick={onCancel}>
          Cancel
        </button>
        <button className="primary" disabled={busy || !name.trim()}>
          Create
        </button>
      </div>
    </form>
  )
}
