import { useState } from 'react'
import type { FormEvent } from 'react'
import { postUpdate } from './api'
import type { PrayerRequest } from './api'

const MAX_LENGTH = 1000

type Props = {
  request: PrayerRequest
  onSaved: () => void
  onCancel: () => void
}

/** Form for telling the followers of the user's own request how it is going. */
export function UpdateForm({ request, onSaved, onCancel }: Props) {
  const [text, setText] = useState('')
  /** Changes with the text, so only trying again with the same text can't post it twice. */
  const [key, setKey] = useState(() => crypto.randomUUID())
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await postUpdate(request.id, text, key)
      onSaved()
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }

  return (
    <form className="card" onSubmit={handleSubmit}>
      <p>{request.text}</p>
      <label className="spaced" htmlFor="update">
        How is it going?
      </label>
      <textarea
        id="update"
        rows={4}
        maxLength={MAX_LENGTH}
        disabled={busy}
        value={text}
        onChange={(e) => {
          setText(e.target.value)
          setKey(crypto.randomUUID())
        }}
        autoFocus
      />
      <p className="hint">
        Everyone who can see this request can read the update. The bot also sends it to those
        who follow the request{request.anonymous && ', without your name'}.
      </p>
      {error && <p role="alert">{error}</p>}
      <div className="actions">
        <button type="button" disabled={busy} onClick={onCancel}>
          Cancel
        </button>
        <button className="primary" disabled={busy || !text.trim()}>
          {busy ? 'Posting…' : 'Post update'}
        </button>
      </div>
    </form>
  )
}
