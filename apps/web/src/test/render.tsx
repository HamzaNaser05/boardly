// Shows a page the way the app does: with the router and TanStack Query around it.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter, Route, Routes } from 'react-router'

import { Toaster } from '@/components/ui/sonner'

// Adds TanStack Query only. For a test that sets up its own routes.
export function renderWithQuery(ui: ReactElement) {
  // A new client for each test, so no data is shared. No retries: a failure shows at once.
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      {ui}
      {/* Where toasts (src/lib/notify.ts) appear, as in the app. */}
      <Toaster theme="light" />
    </QueryClientProvider>,
  )
}

export function renderPage(page: ReactElement, path: string) {
  return renderWithQuery(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path={path} element={page} />
        {/* Where a successful log-in or sign-up goes. */}
        <Route path="/boards" element={<p>Boards page</p>} />
        <Route path="/login" element={<p>Log in page</p>} />
        <Route path="/sign-up" element={<p>Sign up page</p>} />
      </Routes>
    </MemoryRouter>,
  )
}
