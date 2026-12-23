// The "..." menu of a custom group (FR-ADM-03). It works like UserMenu.
import { MoreHorizontalIcon, PencilIcon, Trash2Icon } from 'lucide-react'
import { useRef, useState } from 'react'

import { Button } from '@/components/ui/button'
import { Dialog, DialogContent } from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import type { User } from '@/features/auth/useCurrentUser'

import type { Group, Permission } from './admin-api'
import { DeleteGroupContent } from './DeleteGroupContent'
import { GroupForm } from './GroupForm'

export function GroupMenu({
  group,
  permissions,
  currentUser,
}: {
  group: Group
  permissions: Permission[]
  currentUser: User
}) {
  const [openDialog, setOpenDialog] = useState<'edit' | 'delete' | null>(null)
  const menuButtonRef = useRef<HTMLButtonElement>(null)

  const canEdit = currentUser.permissions.includes('group.update')
  const canDelete = currentUser.permissions.includes('group.delete')
  // Nobody can change a built-in group.
  if (group.is_builtin || (!canEdit && !canDelete)) return null

  const closeDialog = () => setOpenDialog(null)

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            ref={menuButtonRef}
            variant="ghost"
            size="icon-sm"
            aria-label={`Actions for ${group.name}`}
          >
            <MoreHorizontalIcon aria-hidden />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          {canEdit && (
            <DropdownMenuItem onSelect={() => setOpenDialog('edit')}>
              <PencilIcon aria-hidden />
              Edit group
            </DropdownMenuItem>
          )}
          {canDelete && (
            <DropdownMenuItem
              variant="destructive"
              onSelect={() => setOpenDialog('delete')}
            >
              <Trash2Icon aria-hidden />
              Delete group
            </DropdownMenuItem>
          )}
        </DropdownMenuContent>
      </DropdownMenu>

      <Dialog open={openDialog !== null} onOpenChange={closeDialog}>
        <DialogContent
          size={openDialog === 'delete' ? 'small' : 'large'}
          // The menu item that opened the window is gone, so the focus goes to the "..." button.
          onCloseAutoFocus={(event) => {
            event.preventDefault()
            menuButtonRef.current?.focus()
          }}
        >
          {openDialog === 'edit' && (
            <GroupForm
              group={group}
              permissions={permissions}
              currentUser={currentUser}
              onSaved={closeDialog}
            />
          )}
          {openDialog === 'delete' && (
            <DeleteGroupContent group={group} onDeleted={closeDialog} />
          )}
        </DialogContent>
      </Dialog>
    </>
  )
}
