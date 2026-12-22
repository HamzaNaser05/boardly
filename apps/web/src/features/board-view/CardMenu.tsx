// The "..." menu of the card window. It has only "Delete card" (FR-CRD-07) for now, and works
// like ListMenu.
import { MoreHorizontalIcon, Trash2Icon } from 'lucide-react'
import { useRef, useState } from 'react'

import { Button } from '@/components/ui/button'
import { Dialog, DialogContent } from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'

import type { BoardCard } from './board-view-api'
import { DeleteCardContent } from './DeleteCardContent'

export function CardMenu({
  card,
  onDeleted,
}: {
  card: BoardCard
  onDeleted: () => void
}) {
  const [isDeleteOpen, setIsDeleteOpen] = useState(false)
  const menuButtonRef = useRef<HTMLButtonElement>(null)

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            ref={menuButtonRef}
            variant="ghost"
            size="icon-sm"
            className="cursor-pointer"
            aria-label="Card actions"
          >
            <MoreHorizontalIcon aria-hidden />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent>
          <DropdownMenuItem
            variant="destructive"
            onSelect={() => setIsDeleteOpen(true)}
          >
            <Trash2Icon aria-hidden />
            Delete card
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>

      <Dialog open={isDeleteOpen} onOpenChange={setIsDeleteOpen}>
        <DialogContent
          // The menu item that opened the dialog is gone by now, so we say where the keyboard
          // focus goes: back to the "..." button.
          onCloseAutoFocus={(event) => {
            event.preventDefault()
            menuButtonRef.current?.focus()
          }}
        >
          <DeleteCardContent card={card} onDeleted={onDeleted} />
        </DialogContent>
      </Dialog>
    </>
  )
}
