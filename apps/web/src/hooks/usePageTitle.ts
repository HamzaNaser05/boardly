// The name of the browser tab: "Roadmap | Boardly".
import { useEffect } from 'react'

const APP_NAME = 'Boardly'

// The most exact part first, because the browser cuts off the end of a long name. A part that is
// undefined, for example while the page loads, is left out.
export function usePageTitle(...parts: (string | undefined)[]) {
  const title = [...parts.filter(Boolean), APP_NAME].join(' | ')

  useEffect(() => {
    document.title = title
    // Leaving the page: the next one must never keep the name of this one.
    return () => {
      document.title = APP_NAME
    }
  }, [title])
}
