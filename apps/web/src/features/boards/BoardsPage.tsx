import { PlaceholderPage } from '@/components/PlaceholderPage'
import { useCurrentUser } from '@/features/auth/useCurrentUser'
import { ApiError } from '@/lib/api-client'

// For now this only shows who is logged in, to prove the API client works.
// It also shows the three states every page needs (NFR-UX-03): loading, error, done.
export function BoardsPage() {
  const { data: user, error, isPending } = useCurrentUser()

  let note: string
  if (isPending) {
    note = 'Loading...'
  } else if (error) {
    note = error instanceof ApiError ? error.message : 'Something went wrong.'
  } else {
    note = `Logged in as ${user.display_name}. The dashboard comes in M3.`
  }

  return <PlaceholderPage title="Your boards" note={note} />
}
