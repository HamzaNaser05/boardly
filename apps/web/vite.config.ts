import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vitest/config'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // The browser calls /api on this same address, and Vite forwards it to the API.
    // One address means no CORS problems, and the refresh token cookie is sent (NFR-SEC-02).
    proxy: { '/api': 'http://localhost:8000' },
  },
  test: {
    // Runs before every test file. Page tests switch to a browser-like page with
    // "// @vitest-environment jsdom" on their first line.
    setupFiles: ['./src/test/setup.ts'],
  },
  resolve: {
    // "@/components/..." means "src/components/..." (also set in tsconfig).
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
})
