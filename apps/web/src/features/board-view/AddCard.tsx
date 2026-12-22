// "Add card", at the bottom of a list (FR-CRD-01).
import { useQueryClient } from '@tanstack/react-query'
import type { RefObject } from 'react'

import { notifySuccess } from '@/lib/notify'

import { AddForm } from './AddForm'
import { createCard, type BoardList } from './board-view-api'
import { boardKeys } from './useBoardView'

export function AddCard({
  list,
  cardCount,
  lastCardRef,
}: {
  list: BoardList
  cardCount: number
  // The last card of the list: the new one, right after adding.
  lastCardRef: RefObject<HTMLElement | null>
}) {
  const queryClient = useQueryClient()

  return (
    <AddForm
      label="Add card"
      fieldLabel="Card title"
      onAdd={async (title) => {
        await createCard(list.board_id, list.id, { title })
        await queryClient.invalidateQueries({
          queryKey: boardKeys.cards(list.board_id),
        })
        notifySuccess('Card added.')
      }}
      itemCount={cardCount}
      scrollToRef={lastCardRef}
      buttonVariant="ghost"
      // The normal hover color of a ghost button is the color of the list itself, so it would
      // not be seen. These mix in some of the text color: more when pressed than on hover.
      buttonClassName="hover:bg-foreground/10 active:bg-foreground/20 dark:hover:bg-foreground/10 dark:active:bg-foreground/20"
      formClassName="p-1 pt-3"
    />
  )
}
