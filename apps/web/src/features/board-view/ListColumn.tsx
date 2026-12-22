// One list of the board: a column with its title and its cards.
import type { BoardCard, BoardList } from './board-view-api'
import { CardTile, type DateSettings } from './CardTile'

export function ListColumn({
  list,
  cards,
  dateSettings,
}: {
  list: BoardList
  cards: BoardCard[]
  dateSettings: DateSettings
}) {
  const titleId = `list-${list.id}`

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
        <span className="text-muted-foreground">
          {cards.length}
          <span className="sr-only">
            {cards.length === 1 ? ' card' : ' cards'}
          </span>
        </span>
      </div>
      {cards.length === 0 ? (
        <p className="px-3 pb-3 text-sm text-muted-foreground">No cards yet</p>
      ) : (
        <ul className="min-h-0 space-y-2 overflow-y-auto px-3 pb-3">
          {cards.map((card) => (
            <li key={card.id}>
              <CardTile card={card} dateSettings={dateSettings} />
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
