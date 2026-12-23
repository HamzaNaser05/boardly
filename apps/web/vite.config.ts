import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vitest/config'

// Page tests that open a dropdown take 1 to 2 seconds in the fake browser (jsdom), so the
// default of 5 seconds is too tight when the computer is busy (or when CI is slow).
const TEST_TIMEOUT_MS = 15_000

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // The browser calls /api on this same address, and Vite forwards it to the API.
    // One address means no CORS problems, and the refresh token cookie is sent (NFR-SEC-02).
    // ws: also forward WebSockets, for the live updates.
    // xfwd: tell the API the visitor's own address, for the rate limits (NFR-SEC-04). Without
    // it every visitor would look like this computer.
    proxy: {
      '/api': { target: 'http://localhost:8000', ws: true, xfwd: true },
    },
  },
  test: {
    // Runs before every test file. Page tests switch to a browser-like page with
    // "// @vitest-environment jsdom" on their first line.
    setupFiles: ['./src/test/setup.ts'],
    testTimeout: TEST_TIMEOUT_MS,
  },
  resolve: {
    // "@/components/..." means "src/components/..." (also set in tsconfig).
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
})
