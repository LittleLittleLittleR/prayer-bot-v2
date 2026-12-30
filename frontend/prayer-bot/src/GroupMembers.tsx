import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import {
  addMember,
  countMembers,
  leaveGroup,
  passOwnership,
  removeMember,
  setCanManage,
  showGroup,
} from './api'
import type { Group, GroupDetails, Member } from './api'
import { useIsOpen } from './useIsOpen'

type Props = {
  group: Group
  /** Called when the user is no longer in the group. */
  onLeft: () => void
  /** Called when someone was removed, because their requests go too. */
  onMemberRemoved: () => void
}

/** Something that needs a second tap, with the words that explain it. */
type Question = { text: string; yes: string; run: () => Promise<void>; after?: () => void; leaving?: boolean }

/** A closed panel with the group's members and what the user may change about them. */
export function GroupMembers({ group, onLeft, onMemberRemoved }: Props) {
  const [details, setDetails] = useState<GroupDetails | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [username, setUsername] = useState('')
  /** The member whose choices are open. */
  const [selected, setSelected] = useState<number | null>(null)
  const [question, setQuestion] = useState<Question | null>(null)
  const isOpen = useIsOpen()

  useEffect(() => {
    showGroup(group.id).then(setDetails, (e: Error) => setError(e.message))
  }, [group.id])

  /** Makes a change, then loads the members again, also if the change failed. */
  async function change(run: () => Promise<void>, after?: () => void, leaving = false) {
    setBusy(true)
    setError('')
    let failure = ''
    try {
      await run()
      if (isOpen.current) after?.()
      if (leaving) return // The user can't load this group any more.
    } catch (e) {
      failure = (e as Error).message
    }
    if (!isOpen.current) return
    try {
      setDetails(await showGroup(group.id))
    } catch (e) {
      setDetails(null) // Never leave an old list on screen.
      failure ||= (e as Error).message
    }
    setError(failure)
    setSelected(null)
    setQuestion(null)
    setBusy(false)
  }

  function handleAdd(event: FormEvent) {
    event.preventDefault()
    change(
      () => addMember(group.id, username),
      () => setUsername(''),
    )
  }

  function askToLeave() {
    const next = details?.members.find((member) => !member.me)
    setSelected(null)
    setQuestion({
      text: !next
        ? 'Leave? You are the last one here, so the group will be deleted.'
        : details?.mine
          ? `Leave? ${next.name} will become the owner, and your requests will no longer be shared here.`
          : 'Leave? Your requests will no longer be shared with this group.',
      yes: 'Yes, leave',
      run: () => leaveGroup(group.id),
      after: onLeft,
      leaving: true,
    })
  }

  function choices({ id, name, can_manage }: Member) {
    return (
      <div className="choices">
        {details?.mine && (
          <>
            <button
              disabled={busy}
              onClick={() => change(() => setCanManage(group.id, id, !can_manage))}
            >
              {can_manage ? 'Stop them adding and removing people' : 'Let them add and remove people'}
            </button>
            <button
              disabled={busy}
              onClick={() =>
                setQuestion({
                  text: `Make ${name} the owner? You will become an ordinary member.`,
                  yes: 'Yes, make owner',
                  run: () => passOwnership(group.id, id),
                })
              }
            >
              Make owner
            </button>
          </>
        )}
        <button
          className="danger"
          disabled={busy}
          onClick={() =>
            setQuestion({
              text: `Remove ${name}? Their requests will no longer be shared here.`,
              yes: 'Yes, remove',
              run: () => removeMember(group.id, id),
              after: onMemberRemoved,
            })
          }
        >
          Remove from group
        </button>
      </div>
    )
  }

  /** The owner can change everyone else. Others who manage can't change each other. */
  function canChange(member: Member) {
    return !member.me && (details?.mine || (details?.can_manage && !member.can_manage))
  }

  const confirmation = question && (
    <>
      <p>{question.text}</p>
      <div className="actions">
        <button disabled={busy} onClick={() => setQuestion(null)}>
          Cancel
        </button>
        <button
          className="danger"
          disabled={busy}
          onClick={() => change(question.run, question.after, question.leaving)}
        >
          {question.yes}
        </button>
      </div>
    </>
  )

  return (
    <details className="card">
      <summary>{countMembers(details?.members.length ?? group.member_count)}</summary>
      {details?.can_manage && (
        <form onSubmit={handleAdd}>
          <label htmlFor="username">Add someone by their Telegram username</label>
          <div className="row">
            <input
              id="username"
              placeholder="@username"
              maxLength={50}
              autoComplete="off"
              autoCapitalize="none"
              disabled={busy}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
            <button className="outlined" disabled={busy || !username.trim()}>
              Add
            </button>
          </div>
          <p className="hint">They need to have opened this bot once. Check that the right name appears.</p>
        </form>
      )}
      {error && <p role="alert">{error}</p>}
      <ul>
        {details?.members.map((member) => (
          <li key={member.id}>
            <div className="row">
              <span>
                {member.name}
                {member.me && ' (you)'}
                {member.can_manage && (
                  <span className="hint">{member.owner ? ' · Owner' : ' · Can add people'}</span>
                )}
              </span>
              {canChange(member) && (
                <button
                  aria-expanded={selected === member.id}
                  disabled={busy}
                  onClick={() => {
                    setSelected(selected === member.id ? null : member.id)
                    setQuestion(null)
                  }}
                >
                  Change
                </button>
              )}
            </div>
            {selected === member.id && (confirmation || choices(member))}
          </li>
        ))}
      </ul>
      {question && selected === null && confirmation}
      {details && !question && (
        <div className="actions">
          <button className="danger" disabled={busy} onClick={askToLeave}>
            Leave group
          </button>
        </div>
      )}
    </details>
  )
}
