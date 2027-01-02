import { telegram } from './telegram'

export type Visibility = 'only_me' | 'groups' | 'public'

/** What the user fills in. */
export type RequestInput = {
  text: string
  /** Longer details, shown when the request is opened. May be empty. */
  description: string
  visibility: Visibility
  anonymous: boolean
  /** The groups that can see it, when the visibility is "groups". */
  group_ids: number[]
}

/** How a request is going, as told by its requester. */
export type RequestUpdate = { id: number; text: string; created_at: string }

export type PrayerRequest = Omit<RequestInput, 'group_ids'> & {
  id: number
  created_at: string
  mine: boolean
  /** The requester's name, or null if they chose to hide it. */
  name: string | null
  /** Whether the user has prayed for it. */
  prayed: boolean
  /** Whether the user gets its updates. */
  followed: boolean
  /** The newest comes first. */
  updates: RequestUpdate[]
  /** How many people prayed, or null on other people's requests. */
  prayer_count: number | null
  /** The groups it is shared with. Always empty on other people's requests. */
  groups: { id: number; name: string }[]
}

export type Group = {
  id: number
  name: string
  /** Whether the user owns the group. */
  mine: boolean
  /** Whether the user may add and remove people. */
  can_manage: boolean
  member_count: number
}

export type Member = {
  id: number
  name: string
  owner: boolean
  can_manage: boolean
  me: boolean
}

export type GroupDetails = Group & {
  /** The earliest member comes first. */
  members: Member[]
}

/** Which requests to list: a group's (by its id), or one of the other tabs. */
export type Source = 'mine' | 'followed' | 'public' | number

const REQUESTS = '/api/prayer-requests'
const GROUPS = '/api/groups'

/** An error that means the user's prayer has been counted, so there is nothing to send. */
export class AlreadyCounted extends Error {}

/** Calls the backend as the signed-in Telegram user. Throws a readable error. */
async function call(
  url: string,
  method = 'GET',
  body?: object | Blob,
): Promise<Response> {
  const response = await fetch(url, {
    method,
    body: body instanceof Blob ? body : body && JSON.stringify(body),
    headers: {
      Authorization: `tma ${telegram?.initData ?? ''}`,
      'Content-Type': body instanceof Blob ? body.type : 'application/json',
    },
  }).catch(() => {
    throw new Error('Could not reach the server. Please try again.')
  })
  if (response.status === 401) {
    throw new Error('Your session has ended. Please reopen the app from Telegram.')
  }
  if ([403, 404, 409, 413, 415, 429, 502, 504].includes(response.status)) {
    // The backend says what is wrong, in words meant for the user. Vercel's own errors
    // have no such words, and get the message below.
    const answer = await response.json().catch(() => null)
    if (typeof answer?.detail === 'string') {
      // 409 also comes from groups, which don't look at the kind of error.
      const counted = response.status === 409 || response.status === 504
      throw counted ? new AlreadyCounted(answer.detail) : new Error(answer.detail)
    }
  }
  if (!response.ok) {
    throw new Error('Something went wrong. Please try again.')
  }
  return response
}

export async function listRequests(source: Source): Promise<PrayerRequest[]> {
  const urls = {
    mine: REQUESTS,
    followed: `${REQUESTS}/followed`,
    public: `${REQUESTS}/public`,
  }
  const url =
    typeof source === 'number' ? `${GROUPS}/${source}/prayer-requests` : urls[source]
  return (await call(url)).json()
}

/** Adds a request, or changes an existing one when an id is given. */
export async function saveRequest(input: RequestInput, id?: number): Promise<void> {
  await (id === undefined
    ? call(REQUESTS, 'POST', input)
    : call(`${REQUESTS}/${id}`, 'PUT', input))
}

export async function deleteRequest(id: number): Promise<void> {
  await call(`${REQUESTS}/${id}`, 'DELETE')
}

/** Marks a request as prayed for, and sends the requester the words or recording, if any. */
export async function sendPrayer(id: number, prayer?: string | Blob): Promise<void> {
  if (prayer instanceof Blob) {
    await call(`${REQUESTS}/${id}/voice-prayer`, 'POST', prayer)
  } else {
    await call(`${REQUESTS}/${id}/prayers`, 'POST', prayer ? { text: prayer } : undefined)
  }
}

export async function setFollowed(id: number, followed: boolean): Promise<void> {
  await call(`${REQUESTS}/${id}/follow`, followed ? 'PUT' : 'DELETE')
}

/**
 * Adds an update to the user's own request, and sends it to the followers. Trying again
 * with the same key never adds it twice.
 */
export async function postUpdate(id: number, text: string, key: string): Promise<void> {
  await call(`${REQUESTS}/${id}/updates`, 'POST', { text, key })
}

export async function deleteUpdate(id: number, updateId: number): Promise<void> {
  await call(`${REQUESTS}/${id}/updates/${updateId}`, 'DELETE')
}

export async function listGroups(): Promise<Group[]> {
  return (await call(GROUPS)).json()
}

export async function showGroup(id: number): Promise<GroupDetails> {
  return (await call(`${GROUPS}/${id}`)).json()
}

export async function createGroup(name: string): Promise<Group> {
  return (await call(GROUPS, 'POST', { name })).json()
}

export async function addMember(groupId: number, username: string): Promise<void> {
  await call(`${GROUPS}/${groupId}/members`, 'POST', { username })
}

export async function setCanManage(
  groupId: number,
  memberId: number,
  canManage: boolean,
): Promise<void> {
  const url = `${GROUPS}/${groupId}/members/${memberId}`
  await call(url, 'PATCH', { can_manage: canManage })
}

export async function passOwnership(groupId: number, memberId: number): Promise<void> {
  await call(`${GROUPS}/${groupId}/owner`, 'PUT', { member_id: memberId })
}

export async function leaveGroup(id: number): Promise<void> {
  await call(`${GROUPS}/${id}/members/me`, 'DELETE')
}

export async function removeMember(groupId: number, memberId: number): Promise<void> {
  await call(`${GROUPS}/${groupId}/members/${memberId}`, 'DELETE')
}

export function countMembers(count: number) {
  return count === 1 ? '1 member' : `${count} members`
}
