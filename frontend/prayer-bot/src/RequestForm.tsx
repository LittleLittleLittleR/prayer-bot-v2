import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { listGroups, saveRequest } from './api'
import type { Group, PrayerRequest, Visibility } from './api'
import { askToNotify } from './telegram'

const MAX_LENGTH = 1000
const MAX_DESCRIPTION_LENGTH = 3000

type Props = {
  /** The request to edit. Leave it out to add a new one. */
  request?: PrayerRequest
  /** The group that is open. A new request starts out shared with it. */
  group?: Group
  onSaved: () => void
  onCancel: () => void
}

/** Form for adding or editing a prayer request. */
export function RequestForm({ request, group, onSaved, onCancel }: Props) {
  const [text, setText] = useState(request?.text ?? '')
  const [description, setDescription] = useState(request?.description ?? '')
  const [visibility, setVisibility] = useState<Visibility>(
    request?.visibility ?? (group ? 'groups' : 'only_me'),
  )
  const [groupIds, setGroupIds] = useState<number[]>(
    request ? request.groups.map((shared) => shared.id) : group ? [group.id] : [],
  )
  /** The user's groups, or null while they are loading. */
  const [groups, setGroups] = useState<Group[] | null>(null)
  const [anonymous, setAnonymous] = useState(request?.anonymous ?? false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    listGroups().then(showGroups, (e: Error) => setError(e.message))
  }, [])

  /** Also unticks groups the user is no longer in, because they have no checkbox. */
  function showGroups(current: Group[]) {
    setGroups(current)
    setGroupIds((ids) => ids.filter((id) => current.some((group) => group.id === id)))
  }

  function toggleGroup(id: number) {
    setGroupIds((ids) => (ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id]))
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await saveRequest(
        { text, description, visibility, anonymous, group_ids: groupIds },
        request?.id,
      )
      if (visibility !== 'only_me') askToNotify()
      onSaved()
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
      // Saving fails if the user has just been removed from a group.
      listGroups().then(showGroups, () => {})
    }
  }

  return (
    <form className="card" onSubmit={handleSubmit}>
      <label htmlFor="text">What would you like prayer for?</label>
      <textarea
        id="text"
        rows={3}
        maxLength={MAX_LENGTH}
        disabled={busy}
        value={text}
        onChange={(e) => setText(e.target.value)}
        autoFocus
      />
      <label htmlFor="description">More details (optional)</label>
      <textarea
        id="description"
        rows={3}
        maxLength={MAX_DESCRIPTION_LENGTH}
        disabled={busy}
        value={description}
        onChange={(e) => setDescription(e.target.value)}
      />
      <fieldset disabled={busy}>
        <legend>Who can see this?</legend>
        <label>
          <input
            type="radio"
            name="visibility"
            checked={visibility === 'only_me'}
            onChange={() => setVisibility('only_me')}
          />
          Only me
        </label>
        <label>
          <input
            type="radio"
            name="visibility"
            checked={visibility === 'groups'}
            onChange={() => setVisibility('groups')}
          />
          My groups
        </label>
        {visibility === 'groups' && (
          <div className="choices">
            {groups?.length === 0 && (
              <p className="hint">You are not in a group yet. Start one in the Groups tab.</p>
            )}
            {groups?.map(({ id, name }) => (
              <label key={id}>
                <input
                  type="checkbox"
                  checked={groupIds.includes(id)}
                  onChange={() => toggleGroup(id)}
                />
                {name}
              </label>
            ))}
          </div>
        )}
        <label>
          <input
            type="radio"
            name="visibility"
            checked={visibility === 'public'}
            onChange={() => setVisibility('public')}
          />
          Everyone using the bot
        </label>
        {visibility !== 'only_me' && (
          <label>
            <input
              type="checkbox"
              checked={anonymous}
              onChange={(e) => setAnonymous(e.target.checked)}
            />
            Hide my name
          </label>
        )}
      </fieldset>
      {!!request?.updates.length && (
        <p className="hint">Whoever can see the request can also read its updates.</p>
      )}
      {error && <p role="alert">{error}</p>}
      <div className="actions">
        <button type="button" disabled={busy} onClick={onCancel}>
          Cancel
        </button>
        <button
          className="primary"
          disabled={busy || !text.trim() || (visibility === 'groups' && !groupIds.length)}
        >
          Save
        </button>
      </div>
    </form>
  )
}
