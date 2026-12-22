// "Add list", after the last list of the board (FR-LST-01).
import { useQueryClient } from '@tanstack/react-query'
import { useRef } from 'react'

import { notifySuccess } from '@/lib/notify'

import { AddForm } from './AddForm'
import { createList } from './board-view-api'
import { boardKeys } from './useBoardView'

export function AddList({
  boardId,
  listCount,
}: {
  boardId: string
  listCount: number
}) {
  const queryClient = useQueryClient()
  // Every new list pushes the form to the right, so the form itself is scrolled to.
  const formAreaRef = useRef<HTMLDivElement>(null)

  return (
    // scroll-mr-6: when scrolled into view, stop with some space on its right.
    <div ref={formAreaRef} className="scroll-mr-6">
      <AddForm
        label="Add list"
        fieldLabel="List title"
        onAdd={async (title) => {
          await createList(boardId, { title })
          await queryClient.invalidateQueries({
            queryKey: boardKeys.lists(boardId),
          })
          notifySuccess('List added.')
        }}
        itemCount={listCount}
        scrollToRef={formAreaRef}
        buttonVariant="outline"
        formClassName="rounded-xl border bg-muted p-3"
      />
    </div>
  )
}
