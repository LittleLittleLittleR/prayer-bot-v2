/** The parts of Telegram's Mini App script that this app uses. */
type TelegramWebApp = {
  /** Signed user details. Empty when the page is not opened from Telegram. */
  initData: string
  /** The same details, already decoded. Only for display, never to prove who it is. */
  initDataUnsafe: { user?: { allows_write_to_pm?: boolean } }
  ready: () => void
  /** Makes Telegram ask before it closes the app. */
  enableClosingConfirmation: () => void
  disableClosingConfirmation: () => void
  isVersionAtLeast: (version: string) => boolean
  /** Asks the user to let the bot send them messages. */
  requestWriteAccess: () => void
  /** Opens a full web address in the browser, and leaves the app open. */
  openLink: (url: string) => void
}

declare global {
  interface Window {
    Telegram?: { WebApp: TelegramWebApp }
  }
}

export const telegram = window.Telegram?.WebApp

/** Sets whether Telegram asks before it closes the app, while something is unsent. */
export function confirmClosing(confirm: boolean) {
  if (!telegram?.isVersionAtLeast('6.2')) return
  if (confirm) telegram.enableClosingConfirmation()
  else telegram.disableClosingConfirmation()
}

/** Asks to let the bot message the user, unless they already allowed it. */
export function askToNotify() {
  if (telegram?.initDataUnsafe.user?.allows_write_to_pm) return
  if (!telegram?.isVersionAtLeast('6.9')) return
  try {
    telegram.requestWriteAccess()
  } catch {
    // Telegram throws if it is already asking. The request is saved either way.
  }
}

/** Opens the picture guide outside the app, because Telegram has no way back from it. */
export function openGuide() {
  telegram?.openLink(new URL('/guide.html', location.href).href)
}
