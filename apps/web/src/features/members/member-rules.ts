// What the logged-in user may do with each member (docs/permissions.md). This only decides which
// buttons are shown. The API checks every request again.
import type { Board, Member } from '@/features/board-view/board-view-api'

import type { AssignableRole } from './members-api'

export type MemberActions = {
  // The roles they can give this member. Empty: the role is only shown.
  roles: AssignableRole[]
  canRemove: boolean
}

const NO_ACTIONS: MemberActions = { roles: [], canRemove: false }

export function actionsFor(
  member: Member,
  members: Member[],
  board: Board,
  currentUserId: string,
): MemberActions {
  const canManage = board.permissions.includes('member.manage')
  const canManageAdmins = board.permissions.includes('member.manage_admins')
  // For yourself there is only "Leave board".
  if (!canManage || member.id === currentUserId) return NO_ACTIONS

  if (member.role === 'owner') {
    // The API sends permissions, not who is a Super Admin. But only the Owner and a Super Admin
    // have this one, and here somebody else is the Owner.
    if (!canManageAdmins) return NO_ACTIONS
    // Alone on the board, nobody could take over, so the API refuses another role.
    const isAlone = members.length === 1
    return {
      roles: isAlone ? [] : ['admin', 'editor', 'viewer'],
      canRemove: true,
    }
  }
  if (canManageAdmins) {
    return { roles: ['admin', 'editor', 'viewer'], canRemove: true }
  }
  if (member.role === 'admin') return NO_ACTIONS
  return { roles: ['editor', 'viewer'], canRemove: true }
}

// Every member except the Owner (FR-COL-10). A Super Admin who only looks at the board is not in
// the list, so there is nothing to leave.
export function canLeave(members: Member[], currentUserId: string): boolean {
  const me = members.find((member) => member.id === currentUserId)
  return me !== undefined && me.role !== 'owner'
}
