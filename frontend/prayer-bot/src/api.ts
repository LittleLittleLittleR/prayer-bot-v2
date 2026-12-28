import { telegram } from './telegram'

export type PrayerRequest = {
  id: number
  text: string
  created_at: string
}

const API_URL = '/api/prayer-requests'

/** Calls the backend as the signed-in Telegram user. Throws a readable error. */
async function call(options: RequestInit = {}): Promise<Response> {
  const response = await fetch(API_URL, {
    ...options,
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
  if (!response.ok) {
    throw new Error('Something went wrong. Please try again.')
  }
  return response
}

export async function listRequests(): Promise<PrayerRequest[]> {
  return (await call()).json()
}

export async function addRequest(text: string): Promise<PrayerRequest> {
  return (await call({ method: 'POST', body: JSON.stringify({ text }) })).json()
}
