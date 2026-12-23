// The pages of the admin area, and the permission each one needs. The header link, the menu and
// the address /admin all use this list, so they always agree.
import {
  HistoryIcon,
  KeyRoundIcon,
  LayoutDashboardIcon,
  UsersIcon,
  type LucideIcon,
} from 'lucide-react'

import type { PermissionKey } from '@/features/board-view/board-view-api'

type AdminPage = {
  path: string
  label: string
  Icon: LucideIcon
  permission: PermissionKey
}

export const ADMIN_PAGES: AdminPage[] = [
  {
    path: '/admin/users',
    label: 'Users',
    Icon: UsersIcon,
    permission: 'user.view',
  },
  {
    path: '/admin/groups',
    label: 'Groups',
    Icon: KeyRoundIcon,
    permission: 'group.view',
  },
  {
    path: '/admin/boards',
    label: 'Boards',
    Icon: LayoutDashboardIcon,
    permission: 'board.view',
  },
  {
    path: '/admin/activity',
    label: 'Activity log',
    Icon: HistoryIcon,
    permission: 'activity.read',
  },
]

// The admin pages that somebody with these permissions may open.
export function adminPagesFor(permissions: PermissionKey[]) {
  return ADMIN_PAGES.filter((page) => permissions.includes(page.permission))
}
