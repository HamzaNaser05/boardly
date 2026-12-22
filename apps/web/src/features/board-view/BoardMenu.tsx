// The "..." menu in the board header: edit (FR-BRD-03) and delete (FR-BRD-04). It works like
// ListMenu: each action opens a dialog, and only the allowed actions are in the menu.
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

import type { Board } from './board-view-api'
import { DeleteBoardContent } from './DeleteBoardContent'
import { EditBoardContent } from './EditBoardContent'

export function BoardMenu({ board }: { board: Board }) {
  const [openDialog, setOpenDialog] = useState<'edit' | 'delete' | null>(null)
  const menuButtonRef = useRef<HTMLButtonElement>(null)

  const canEdit = board.permissions.includes('board.update')
  const canDelete = board.permissions.includes('board.delete')
  if (!canEdit && !canDelete) return null

  const closeDialog = () => setOpenDialog(null)

  // The menu item that opened the dialog is gone by the time the dialog closes, so we say
  // where the keyboard focus goes: back to the "..." button.
  const returnFocus = (event: Event) => {
    event.preventDefault()
    menuButtonRef.current?.focus()
  }

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            ref={menuButtonRef}
            variant="ghost"
            size="icon-sm"
            className="cursor-pointer"
            aria-label="Board actions"
          >
            <MoreHorizontalIcon aria-hidden />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent>
          {canEdit && (
            <DropdownMenuItem onSelect={() => setOpenDialog('edit')}>
              <PencilIcon aria-hidden />
              Edit board
            </DropdownMenuItem>
          )}
          {canDelete && (
            <DropdownMenuItem
              variant="destructive"
              onSelect={() => setOpenDialog('delete')}
            >
              <Trash2Icon aria-hidden />
              Delete board
            </DropdownMenuItem>
          )}
        </DropdownMenuContent>
      </DropdownMenu>

      {/* Closing a dialog removes its content, so it starts clean the next time. */}
      <Dialog open={openDialog === 'edit'} onOpenChange={closeDialog}>
        <DialogContent onCloseAutoFocus={returnFocus}>
          <EditBoardContent board={board} onSaved={closeDialog} />
        </DialogContent>
      </Dialog>
      <Dialog open={openDialog === 'delete'} onOpenChange={closeDialog}>
        <DialogContent onCloseAutoFocus={returnFocus}>
          <DeleteBoardContent board={board} />
        </DialogContent>
      </Dialog>
    </>
  )
}
