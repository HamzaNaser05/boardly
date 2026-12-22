// One list of the board: a column with its title, its menu, its cards and "Add card".
import { useRef } from 'react'

import { AddCard } from './AddCard'
import type { BoardCard, BoardList } from './board-view-api'
import { CardTile } from './CardTile'
import type { DateSettings } from './DueDate'
import { ListMenu } from './ListMenu'

export function ListColumn({
  list,
  cards,
  dateSettings,
  canRename,
  canDelete,
  canAddCard,
}: {
  list: BoardList
  cards: BoardCard[]
  dateSettings: DateSettings
  canRename: boolean
  canDelete: boolean
  canAddCard: boolean
}) {
  const titleId = `list-${list.id}`
  const lastCardRef = useRef<HTMLLIElement>(null)

  return (
    // As tall as its cards, but never taller than the board: then the cards scroll inside.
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
        <p className="px-3 pb-3 text-sm text-muted-foreground">No cards yet</p>
      ) : (
        <ul className="min-h-0 space-y-2 overflow-y-auto px-3 pb-3">
          {cards.map((card, index) => (
            <li
              key={card.id}
              ref={index === cards.length - 1 ? lastCardRef : undefined}
            >
              <CardTile card={card} dateSettings={dateSettings} />
            </li>
          ))}
        </ul>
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
  )
}
