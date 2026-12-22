// A circle with a user's initials. The full name is its label for screen readers, and shows
// when the mouse rests on it.
import type { ComponentProps } from 'react'

import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import { getInitials } from '@/lib/initials'

export function UserAvatar({
  name,
  size,
}: {
  name: string
  size?: ComponentProps<typeof Avatar>['size']
}) {
  return (
    <Avatar role="img" aria-label={name} title={name} size={size}>
      <AvatarFallback>{getInitials(name)}</AvatarFallback>
    </Avatar>
  )
}
