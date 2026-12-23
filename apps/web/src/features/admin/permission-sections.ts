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

export type SectionInfo = { title: string; Icon: LucideIcon }

// The activity log uses these too, so the same thing has the same icon everywhere.
export const BOARD_SECTIONS = {
  board: { title: 'Boards', Icon: LayoutDashboardIcon },
  member: { title: 'Board members', Icon: UsersIcon },
  list: { title: 'Lists', Icon: ListIcon },
  card: { title: 'Cards', Icon: StickyNoteIcon },
  comment: { title: 'Comments', Icon: MessageSquareIcon },
} satisfies Record<string, SectionInfo>
// All the others: user.*, group.* and activity.*
const ADMINISTRATION: SectionInfo = {
  title: 'Administration',
  Icon: ShieldIcon,
}

const isBoardSection = (
  prefix: string,
): prefix is keyof typeof BOARD_SECTIONS =>
  Object.hasOwn(BOARD_SECTIONS, prefix)

export type PermissionSection = SectionInfo & { permissions: Permission[] }

// Keeps the order of the API, and leaves out empty sections.
export function toSections(permissions: Permission[]): PermissionSection[] {
  const sections: PermissionSection[] = []
  for (const permission of permissions) {
    const prefix = permission.key.split('.')[0]
    const info = isBoardSection(prefix)
      ? BOARD_SECTIONS[prefix]
      : ADMINISTRATION
    const section = sections.find((other) => other.title === info.title)
    if (section) section.permissions.push(permission)
    else sections.push({ ...info, permissions: [permission] })
  }
  return sections
}
