/** The parts of Telegram's Mini App script that this app uses. */
type TelegramWebApp = {
  /** Signed user details. Empty when the page is not opened from Telegram. */
  initData: string
  ready: () => void
}

declare global {
  interface Window {
    Telegram?: { WebApp: TelegramWebApp }
  }
}

export const telegram = window.Telegram?.WebApp
