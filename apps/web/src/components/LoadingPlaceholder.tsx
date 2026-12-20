// The frame around skeleton shapes (the grey pulsing blocks shown while data loads).
// Screen readers cannot see the blocks, so they get the words "Loading..." instead.
import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

export function LoadingPlaceholder({
  className,
  children,
}: {
  className?: string
  children: ReactNode
}) {
  return (
    <div role="status" className={cn('space-y-4', className)}>
      <span className="sr-only">Loading...</span>
      {children}
    </div>
  )
}
