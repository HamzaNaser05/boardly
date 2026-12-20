// The app's root component: restores the session, and gives every page the server data
// tools (TanStack Query) and the router, which picks the page from the address.
import { QueryClientProvider } from '@tanstack/react-query'
import { useEffect } from 'react'
import { RouterProvider } from 'react-router'

import { restoreSession } from '@/features/auth/restore-session'
import { AppToaster } from '@/features/settings/AppToaster'
import { ThemeSync } from '@/features/settings/ThemeSync'
import { queryClient } from '@/lib/query-client'
import { router } from '@/router'

function App() {
  // Once, when the app starts: is the user still logged in? (Safe to run twice in
  // development: only one refresh is sent at a time.)
  useEffect(() => {
    void restoreSession()
  }, [])

  return (
    <QueryClientProvider client={queryClient}>
      <ThemeSync />
      <AppToaster />
      <RouterProvider router={router} />
    </QueryClientProvider>
  )
}

export default App
