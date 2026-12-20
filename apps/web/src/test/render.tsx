// Shows a page the way the app does: with the router and TanStack Query around it.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter, Route, Routes } from 'react-router'

export function renderPage(page: ReactElement, path: string) {
  // A new client for each test, so no data is shared. No retries: a failure shows at once.
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path={path} element={page} />
          {/* Where a successful log-in or sign-up goes. */}
          <Route path="/boards" element={<p>Boards page</p>} />
          <Route path="/login" element={<p>Log in page</p>} />
          <Route path="/sign-up" element={<p>Sign up page</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}
