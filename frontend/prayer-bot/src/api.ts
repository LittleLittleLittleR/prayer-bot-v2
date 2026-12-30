import { telegram } from './telegram'

/** What the user fills in. */
export type RequestInput = {
  text: string
  /** Longer details, shown when the request is opened. May be empty. */
  description: string
  visibility: 'only_me' | 'public'
  anonymous: boolean
}

export type PrayerRequest = RequestInput & {
  id: number
  created_at: string
  mine: boolean
  /** The requester's name, or null if they chose to hide it. */
  name: string | null
  /** Whether the user has prayed for it. */
  prayed: boolean
  /** How many people prayed, or null on other people's requests. */
  prayer_count: number | null
}

export type Tab = 'mine' | 'public'

const API_URL = '/api/prayer-requests'

/** Calls the backend as the signed-in Telegram user. Throws a readable error. */
async function call(path: string, method = 'GET', body?: RequestInput): Promise<Response> {
  const response = await fetch(API_URL + path, {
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
  if (response.status === 404) {
    throw new Error('This prayer request no longer exists.')
  }
  if (!response.ok) {
    throw new Error('Something went wrong. Please try again.')
  }
  return response
}

export async function listRequests(tab: Tab): Promise<PrayerRequest[]> {
  return (await call(tab === 'public' ? '/public' : '')).json()
}

/** Adds a request, or changes an existing one when an id is given. */
export async function saveRequest(input: RequestInput, id?: number): Promise<void> {
  await (id === undefined ? call('', 'POST', input) : call(`/${id}`, 'PUT', input))
}

export async function deleteRequest(id: number): Promise<void> {
  await call(`/${id}`, 'DELETE')
}

export async function sendPrayer(id: number): Promise<void> {
  await call(`/${id}/prayers`, 'POST')
}
