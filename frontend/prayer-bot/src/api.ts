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

export type PrayerRequest = Omit<RequestInput, 'group_ids'> & {
  id: number
  created_at: string
  mine: boolean
  /** The requester's name, or null if they chose to hide it. */
  name: string | null
  /** Whether the user has prayed for it. */
  prayed: boolean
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

/** Which requests to list: the user's own, a group's (by its id), or everyone's. */
export type Source = 'mine' | 'public' | number

const REQUESTS = '/api/prayer-requests'
const GROUPS = '/api/groups'

/** Calls the backend as the signed-in Telegram user. Throws a readable error. */
async function call(url: string, method = 'GET', body?: object): Promise<Response> {
  const response = await fetch(url, {
    method,
    body: body && JSON.stringify(body),
    headers: {
      Authorization: `tma ${telegram?.initData ?? ''}`,
      'Content-Type': 'application/json',
    },
  }).catch(() => {
    throw new Error('Could not reach the server. Please try again.')
  })
  if (response.status === 401) {
    throw new Error('Your session has ended. Please reopen the app from Telegram.')
  }
  if (response.status === 403 || response.status === 404) {
    // The backend says what is wrong, in words meant for the user.
    throw new Error((await response.json()).detail)
  }
  if (!response.ok) {
    throw new Error('Something went wrong. Please try again.')
  }
  return response
}

export async function listRequests(source: Source): Promise<PrayerRequest[]> {
  const urls = { mine: REQUESTS, public: `${REQUESTS}/public` }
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

export async function sendPrayer(id: number): Promise<void> {
  await call(`${REQUESTS}/${id}/prayers`, 'POST')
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
