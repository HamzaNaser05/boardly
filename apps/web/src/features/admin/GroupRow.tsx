// One permission group. A click on it shows what the group allows.
import { ChevronDownIcon, UsersIcon } from 'lucide-react'
import { useId, useState } from 'react'
import { Link } from 'react-router'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import type { User } from '@/features/auth/useCurrentUser'
import { cn } from '@/lib/utils'

import type { Group, Permission } from './admin-api'
import { GroupMenu } from './GroupMenu'
import { toSections } from './permission-sections'

export function GroupRow({
  group,
  permissions,
  currentUser,
}: {
  group: Group
  // Every permission that exists, with its description.
  permissions: Permission[]
  currentUser: User | undefined
}) {
  const [isOpen, setIsOpen] = useState(false)
  const detailsId = useId()

  const count = group.permissions.length
  const sections = toSections(
    permissions.filter(({ key }) => group.permissions.includes(key)),
  )

  return (
    <li className="py-1">
      <div className="flex items-center gap-2">
        <button
          type="button"
          aria-expanded={isOpen}
          aria-controls={detailsId}
          onClick={() => setIsOpen(!isOpen)}
          className="flex min-w-0 flex-1 cursor-pointer items-center gap-3 rounded-md py-2 text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <ChevronDownIcon
            aria-hidden
            className={cn(
              'size-4 shrink-0 text-muted-foreground transition-transform',
              !isOpen && '-rotate-90',
            )}
          />
          <span className="min-w-0 flex-1 wrap-anywhere">
            <span className="block text-base">{group.name}</span>
            <span className="block text-sm text-muted-foreground">
              {count} {count === 1 ? 'permission' : 'permissions'}
            </span>
          </span>
          {group.is_builtin && <Badge variant="secondary">Built-in</Badge>}
        </button>
        {/* A role on a board is in the members window of that board, not on the Users page. */}
        {group.scope === 'system' &&
          currentUser?.permissions.includes('user.view') && (
            <Button asChild variant="outline" size="sm">
              <Link
                to={`/admin/users?group_id=${group.id}`}
                // Which group, for screen readers.
                aria-label={`See users: ${group.name}`}
              >
                <UsersIcon aria-hidden />
                {/* On a phone there is only room for the icon. */}
                <span className="hidden sm:inline">See users</span>
              </Link>
            </Button>
          )}
        {currentUser && (
          <GroupMenu
            group={group}
            permissions={permissions}
            currentUser={currentUser}
          />
        )}
      </div>
      <div
        id={detailsId}
        hidden={!isOpen}
        // Starts where the name starts.
        className="gap-x-8 pt-3 pb-3 pl-7 sm:columns-2"
      >
        {sections.map((section) => (
          <div key={section.title} className="mb-6 break-inside-avoid">
            <h3 className="flex items-center gap-2 text-base font-semibold">
              <section.Icon aria-hidden className="size-4" />
              {section.title}
            </h3>
            {/* pl-6: starts under the title, not under its icon. */}
            <ul className="mt-2 space-y-2 pl-6 text-sm text-muted-foreground">
              {section.permissions.map(({ key, description }) => (
                <li key={key}>{description}</li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </li>
  )
}
