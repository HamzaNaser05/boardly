// Puts the permissions under a title, by the first part of their key: "card.delete" is in "Cards".
import type { Permission } from './admin-api'

const SECTION_TITLES: Record<string, string> = {
  board: 'Boards',
  member: 'Board members',
  list: 'Lists',
  card: 'Cards',
  comment: 'Comments',
}
// All the others: user.*, group.* and activity.*
const ADMIN_TITLE = 'Administration'

export type PermissionSection = { title: string; permissions: Permission[] }

// Keeps the order of the API, and leaves out empty sections.
export function toSections(permissions: Permission[]): PermissionSection[] {
  const sections: PermissionSection[] = []
  for (const permission of permissions) {
    const title = SECTION_TITLES[permission.key.split('.')[0]] ?? ADMIN_TITLE
    const section = sections.find((other) => other.title === title)
    if (section) section.permissions.push(permission)
    else sections.push({ title, permissions: [permission] })
  }
  return sections
}
