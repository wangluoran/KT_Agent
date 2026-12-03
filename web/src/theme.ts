import { useCallback, useEffect, useState } from 'react'

const KEY = 'kt-dark'

function initialDark(): boolean {
  try {
    const v = localStorage.getItem(KEY)
    if (v === '0') return false
    if (v === '1') return true
  } catch {
    /* ignore */
  }
  return true
}

export function useTheme() {
  const [dark, setDark] = useState<boolean>(initialDark)

  useEffect(() => {
    document.body.classList.toggle('dark', dark)
    try {
      localStorage.setItem(KEY, dark ? '1' : '0')
    } catch {
      /* ignore */
    }
  }, [dark])

  const toggle = useCallback(() => setDark((d) => !d), [])

  return { dark, toggle }
}
