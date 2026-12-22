// One list of the board: a column with its title, its menu, its cards and "Add card".
import {
  SortableContext,
  useSortable,
  verticalListSortingStrategy,
} from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { useRef } from 'react'

import { cn } from '@/lib/utils'

import { AddCard } from './AddCard'
import type { BoardCard, BoardList } from './board-view-api'
import type { DateSettings } from './DueDate'
import { ListMenu } from './ListMenu'
import { LIST_WIDTH } from './list-width'
import { SortableCard } from './SortableCard'

export function ListColumn({
  list,
  cards,
  dateSettings,
  canRename,
  canDelete,
  canMove,
  canAddCard,
  canMoveCards,
}: {
  list: BoardList
  cards: BoardCard[]
  dateSettings: DateSettings
  canRename: boolean
  canDelete: boolean
  canMove: boolean
  canAddCard: boolean
  canMoveCards: boolean
}) {
  const titleId = `list-${list.id}`
  const lastCardRef = useRef<HTMLLIElement>(null)
  // The list can be dragged, and it is a place to drop another list or a card. The whole column
  // counts for a card: also an empty list, and the space under a short one.
  const { setNodeRef, listeners, transform, transition, isDragging } =
    useSortable({
      id: list.id,
      data: { listId: list.id },
      disabled: { draggable: !canMove, droppable: !canMove && !canMoveCards },
    })

  return (
    <li
      ref={setNodeRef}
      // Moves the list out of the way while another one is dragged over it.
      style={{ transform: CSS.Translate.toString(transform), transition }}
      // While it is dragged, a pale list marks the place where it will land.
      className={cn('flex flex-col', LIST_WIDTH, isDragging && 'opacity-40')}
    >
      {/* As tall as its cards, but never taller than the board: then the cards scroll inside. */}
      <section
        aria-labelledby={titleId}
        className="flex min-h-0 flex-col rounded-xl border bg-muted"
      >
        <div className="flex items-start text-sm">
          {/* The list is dragged by this part. The menu is outside it: its dialogs pass their
              mouse events up to here, so selecting text in "Rename" would drag the list. */}
          <div
            className={cn(
              'flex min-w-0 grow items-start justify-between gap-2 pt-3 pb-2 pl-3',
              canMove && 'cursor-grab select-none',
            )}
            {...listeners}
          >
            <h2 id={titleId} className="font-semibold wrap-anywhere">
              {list.title}
            </h2>
            <span className="shrink-0 text-muted-foreground">
              {cards.length}
              <span className="sr-only">
                {cards.length === 1 ? ' card' : ' cards'}
              </span>
            </span>
          </div>
          <div className="shrink-0 pt-3 pr-3 pl-1">
            <ListMenu
              list={list}
              cardCount={cards.length}
              canRename={canRename}
              canDelete={canDelete}
            />
          </div>
        </div>
        {cards.length === 0 ? (
          <p className="px-3 pb-3 text-sm text-muted-foreground">
            No cards yet
          </p>
        ) : (
          <SortableContext
            items={cards.map((card) => card.id)}
            strategy={verticalListSortingStrategy}
          >
            <ul className="min-h-0 space-y-2 overflow-y-auto px-3 pb-3">
              {cards.map((card, index) => (
                <li
                  key={card.id}
                  ref={index === cards.length - 1 ? lastCardRef : undefined}
                >
                  <SortableCard
                    card={card}
                    dateSettings={dateSettings}
                    canMove={canMoveCards}
                  />
                </li>
              ))}
            </ul>
          </SortableContext>
        )}
        {/* Outside the scrolling part, so it is always in view, also in a long list. */}
        {canAddCard && (
          <div className="shrink-0 px-2 pb-2">
            <AddCard
              list={list}
              cardCount={cards.length}
              lastCardRef={lastCardRef}
            />
          </div>
        )}
      </section>
    </li>
  )
}
