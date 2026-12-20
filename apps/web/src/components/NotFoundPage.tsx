import { Link } from 'react-router'

import { PlaceholderPage } from '@/components/PlaceholderPage'

export function NotFoundPage() {
  return (
    <>
      <PlaceholderPage
        title="Page not found"
        note="This address does not exist."
      />
      <p className="mx-auto max-w-xl px-6">
        <Link className="font-semibold text-primary underline" to="/boards">
          Go to your boards
        </Link>
      </p>
    </>
  )
}
