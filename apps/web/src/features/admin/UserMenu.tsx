// The "..." menu of one user (FR-ADM-02, FR-ADM-04). It works like BoardMenu: only the actions
// that the logged-in user has the permission for are in it, and each one opens a window. The API
// can still refuse, for example for the last Super Admin: then the window says why.
import {
  KeyRoundIcon,
  MoreHorizontalIcon,
  PencilIcon,
  Trash2Icon,
  UserCheckIcon,
  UserXIcon,
} from 'lucide-react'
import { useRef, useState } from 'react'

import { Button } from '@/components/ui/button'
import { Dialog, DialogContent } from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { authErrorMessage } from '@/features/auth/auth-errors'
import type { User } from '@/features/auth/useCurrentUser'
import { notifyError } from '@/lib/notify'

import { activateUser, type AdminUser } from './admin-api'
import { DeactivateUserContent } from './DeactivateUserContent'
import { DeleteUserContent } from './DeleteUserContent'
import { EditUserContent } from './EditUserContent'
import { UserGroupsContent } from './UserGroupsContent'
import { useUserChange } from './useUserChange'

type OpenDialog = 'edit' | 'groups' | 'deactivate' | 'delete'

export function UserMenu({
  user,
  currentUser,
}: {
  user: AdminUser
  currentUser: User
}) {
  const [openDialog, setOpenDialog] = useState<OpenDialog | null>(null)
  const menuButtonRef = useRef<HTMLButtonElement>(null)

  // Without a question: it takes nothing away from anybody.
  const activateMutation = useUserChange({
    user,
    save: () => activateUser(user.id),
    message: () => `${user.display_name} can log in again.`,
  })

  const can = (key: User['permissions'][number]) =>
    currentUser.permissions.includes(key)
  const canEdit = can('user.update')
  // The window shows all the groups, so reading them is needed too.
  const canManageGroups = can('group.assign') && can('group.view')
  // Nobody can block or delete their own account.
  const canBlock = can('user.delete') && user.id !== currentUser.id
  if (!canEdit && !canManageGroups && !canBlock) return null

  const closeDialog = () => setOpenDialog(null)

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            ref={menuButtonRef}
            variant="ghost"
            size="icon-sm"
            aria-label={`Actions for ${user.display_name}`}
          >
            <MoreHorizontalIcon aria-hidden />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          {canEdit && (
            <DropdownMenuItem onSelect={() => setOpenDialog('edit')}>
              <PencilIcon aria-hidden />
              Edit name
            </DropdownMenuItem>
          )}
          {canManageGroups && (
            <DropdownMenuItem onSelect={() => setOpenDialog('groups')}>
              <KeyRoundIcon aria-hidden />
              Manage groups
            </DropdownMenuItem>
          )}
          {canBlock &&
            (user.is_active ? (
              <DropdownMenuItem onSelect={() => setOpenDialog('deactivate')}>
                <UserXIcon aria-hidden />
                Deactivate
              </DropdownMenuItem>
            ) : (
              <DropdownMenuItem
                disabled={activateMutation.isPending}
                onSelect={() =>
                  activateMutation.mutate(undefined, {
                    onError: (error) => notifyError(authErrorMessage(error)),
                  })
                }
              >
                <UserCheckIcon aria-hidden />
                Activate
              </DropdownMenuItem>
            ))}
          {canBlock && (
            <DropdownMenuItem
              variant="destructive"
              onSelect={() => setOpenDialog('delete')}
            >
              <Trash2Icon aria-hidden />
              Delete account
            </DropdownMenuItem>
          )}
        </DropdownMenuContent>
      </DropdownMenu>

      <Dialog open={openDialog !== null} onOpenChange={closeDialog}>
        <DialogContent
          // The two questions are short. The others have the standard size.
          size={
            openDialog === 'deactivate' || openDialog === 'delete'
              ? 'small'
              : 'large'
          }
          // The menu item that opened the window is gone, so the focus goes to the "..." button.
          onCloseAutoFocus={(event) => {
            event.preventDefault()
            menuButtonRef.current?.focus()
          }}
        >
          {openDialog === 'edit' && (
            <EditUserContent user={user} onSaved={closeDialog} />
          )}
          {openDialog === 'groups' && (
            <UserGroupsContent user={user} currentUser={currentUser} />
          )}
          {openDialog === 'deactivate' && (
            <DeactivateUserContent user={user} onSaved={closeDialog} />
          )}
          {openDialog === 'delete' && (
            <DeleteUserContent user={user} onDeleted={closeDialog} />
          )}
        </DialogContent>
      </Dialog>
    </>
  )
}
