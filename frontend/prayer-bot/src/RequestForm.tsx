import { useState } from 'react'
import type { FormEvent } from 'react'
import { saveRequest } from './api'
import type { PrayerRequest } from './api'
import { askToNotify } from './telegram'

const MAX_LENGTH = 1000
const MAX_DESCRIPTION_LENGTH = 3000

type Props = {
  /** The request to edit. Leave it out to add a new one. */
  request?: PrayerRequest
  onSaved: () => void
  onCancel: () => void
}

/** Form for adding or editing a prayer request. */
export function RequestForm({ request, onSaved, onCancel }: Props) {
  const [text, setText] = useState(request?.text ?? '')
  const [description, setDescription] = useState(request?.description ?? '')
  const [isPublic, setIsPublic] = useState(request?.visibility === 'public')
  const [anonymous, setAnonymous] = useState(request?.anonymous ?? false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const visibility = isPublic ? 'public' : 'only_me'
      await saveRequest({ text, description, visibility, anonymous }, request?.id)
      if (isPublic) askToNotify()
      onSaved()
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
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
            checked={!isPublic}
            onChange={() => setIsPublic(false)}
          />
          Only me
        </label>
        <label>
          <input
            type="radio"
            name="visibility"
            checked={isPublic}
            onChange={() => setIsPublic(true)}
          />
          Everyone using the bot
        </label>
        {isPublic && (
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
      {error && <p role="alert">{error}</p>}
      <div className="actions">
        <button type="button" disabled={busy} onClick={onCancel}>
          Cancel
        </button>
        <button className="primary" disabled={busy || !text.trim()}>
          Save
        </button>
      </div>
    </form>
  )
}
