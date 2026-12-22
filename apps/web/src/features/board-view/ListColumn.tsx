// One list of the board: a column with its title, its menu, its cards and "Add card".
import { useDroppable } from '@dnd-kit/core'
import { SortableContext, verticalListSortingStrategy } from '@dnd-kit/sortable'
import { useRef } from 'react'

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
  canAddCard,
  canMoveCards,
}: {
  list: BoardList
  cards: BoardCard[]
  dateSettings: DateSettings
  canRename: boolean
  canDelete: boolean
  canAddCard: boolean
  canMoveCards: boolean
}) {
  const titleId = `list-${list.id}`
  const lastCardRef = useRef<HTMLLIElement>(null)
  // The whole column is a place to drop a card: also an empty list, and the space under a
  // short one.
  const { setNodeRef } = useDroppable({
    id: list.id,
    data: { listId: list.id },
    disabled: !canMoveCards,
  })

  return (
    <li ref={setNodeRef} className={`flex flex-col ${LIST_WIDTH}`}>
      {/* As tall as its cards, but never taller than the board: then the cards scroll inside. */}
      <section
        aria-labelledby={titleId}
        className="flex min-h-0 flex-col rounded-xl border bg-muted"
      >
        <div className="flex items-start justify-between gap-2 px-3 pt-3 pb-2 text-sm">
          <h2 id={titleId} className="font-semibold wrap-anywhere">
            {list.title}
          </h2>
          <div className="flex shrink-0 items-center gap-1">
            <span className="text-muted-foreground">
              {cards.length}
              <span className="sr-only">
                {cards.length === 1 ? ' card' : ' cards'}
              </span>
            </span>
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
