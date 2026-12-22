// The "..." menu of a list: rename (FR-LST-02) and delete (FR-LST-03). Each one opens a
// dialog. Only the actions this user is allowed to do are in the menu.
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

import type { BoardList } from './board-view-api'
import { DeleteListContent } from './DeleteListContent'
import { RenameListContent } from './RenameListContent'

export function ListMenu({
  list,
  cardCount,
  canRename,
  canDelete,
}: {
  list: BoardList
  cardCount: number
  canRename: boolean
  canDelete: boolean
}) {
  const [openDialog, setOpenDialog] = useState<'rename' | 'delete' | null>(null)
  const menuButtonRef = useRef<HTMLButtonElement>(null)

  if (!canRename && !canDelete) return null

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
            size="icon-xs"
            className="cursor-pointer"
            aria-label={`Actions for ${list.title}`}
          >
            <MoreHorizontalIcon aria-hidden />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent>
          {canRename && (
            <DropdownMenuItem onSelect={() => setOpenDialog('rename')}>
              <PencilIcon aria-hidden />
              Rename
            </DropdownMenuItem>
          )}
          {canDelete && (
            <DropdownMenuItem
              variant="destructive"
              onSelect={() => setOpenDialog('delete')}
            >
              <Trash2Icon aria-hidden />
              Delete
            </DropdownMenuItem>
          )}
        </DropdownMenuContent>
      </DropdownMenu>

      {/* Closing a dialog removes its content, so it starts clean the next time. */}
      <Dialog open={openDialog === 'rename'} onOpenChange={closeDialog}>
        <DialogContent onCloseAutoFocus={returnFocus}>
          <RenameListContent list={list} onRenamed={closeDialog} />
        </DialogContent>
      </Dialog>
      <Dialog open={openDialog === 'delete'} onOpenChange={closeDialog}>
        <DialogContent onCloseAutoFocus={returnFocus}>
          <DeleteListContent
            list={list}
            cardCount={cardCount}
            onDeleted={closeDialog}
          />
        </DialogContent>
      </Dialog>
    </>
  )
}
