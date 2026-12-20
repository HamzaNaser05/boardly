// Runs before every test file (set in vite.config.ts).
// Testing Library does not clean up the page between tests by itself here, so we do it.
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

afterEach(() => {
  cleanup()
})
