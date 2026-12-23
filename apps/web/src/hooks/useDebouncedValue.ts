// Returns the value after it has stopped changing for a moment. For a search that calls the API:
// one call when the user stops typing, and not one for every letter.
import { useEffect, useState } from 'react'

export function useDebouncedValue<T>(value: T, delayMs: number): T {
  const [settled, setSettled] = useState(value)

  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), delayMs)
    // A new value before the time is up starts the wait again.
    return () => clearTimeout(timer)
  }, [value, delayMs])

  return settled
}
