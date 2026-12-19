import { useEffect } from 'react'

import { applyTheme, DARK_MODE_QUERY, type Theme } from '@/lib/theme'

// Keeps the page in the chosen theme. Call it once, near the top of the app.
// With "system" it also follows the device when the user switches it.
export function useTheme(theme: Theme) {
  useEffect(() => {
    applyTheme(theme)
    if (theme !== 'system') return

    const query = window.matchMedia(DARK_MODE_QUERY)
    const onChange = () => applyTheme('system')
    query.addEventListener('change', onChange)
    return () => query.removeEventListener('change', onChange)
  }, [theme])
}
