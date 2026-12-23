// Puts the permissions in sections, by the first part of their key: "card.delete" is in "Cards".
import {
  LayoutDashboardIcon,
  ListIcon,
  MessageSquareIcon,
  ShieldIcon,
  StickyNoteIcon,
  UsersIcon,
  type LucideIcon,
} from 'lucide-react'

import type { Permission } from './admin-api'

type SectionInfo = { title: string; Icon: LucideIcon }

const SECTIONS: Record<string, SectionInfo> = {
  board: { title: 'Boards', Icon: LayoutDashboardIcon },
  member: { title: 'Board members', Icon: UsersIcon },
  list: { title: 'Lists', Icon: ListIcon },
  card: { title: 'Cards', Icon: StickyNoteIcon },
  comment: { title: 'Comments', Icon: MessageSquareIcon },
}
// All the others: user.*, group.* and activity.*
const ADMINISTRATION: SectionInfo = {
  title: 'Administration',
  Icon: ShieldIcon,
}

export type PermissionSection = SectionInfo & { permissions: Permission[] }

// Keeps the order of the API, and leaves out empty sections.
export function toSections(permissions: Permission[]): PermissionSection[] {
  const sections: PermissionSection[] = []
  for (const permission of permissions) {
    const info = SECTIONS[permission.key.split('.')[0]] ?? ADMINISTRATION
    const section = sections.find((other) => other.title === info.title)
    if (section) section.permissions.push(permission)
    else sections.push({ ...info, permissions: [permission] })
  }
  return sections
}
