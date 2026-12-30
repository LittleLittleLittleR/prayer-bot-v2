import { useEffect, useRef } from 'react'

/**
 * Tells whether a component is still on screen. Check it after waiting for the server,
 * so that a late answer can't move the user away from what they are doing by then.
 */
export function useIsOpen() {
  const isOpen = useRef(true)
  useEffect(() => {
    isOpen.current = true
    return () => {
      isOpen.current = false
    }
  }, [])
  return isOpen
}
