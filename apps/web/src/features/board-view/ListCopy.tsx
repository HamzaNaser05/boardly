// The copy of a list that follows the pointer while the list is dragged. It only shows the list:
// no buttons and no links, because the real list is still on the page.
import type { BoardCard, BoardList } from './board-view-api'
import { CardTile } from './CardTile'
import type { DateSettings } from './DueDate'

export function ListCopy({
  list,
  cards,
  dateSettings,
}: {
  list: BoardList
  cards: BoardCard[]
  dateSettings: DateSettings
}) {
  return (
    // dnd-kit gives the copy the size of the real column.
    <div className="flex h-full cursor-grabbing flex-col">
      <div className="flex min-h-0 flex-col overflow-hidden rounded-xl border border-ring bg-muted shadow-lg">
        <h2 className="px-3 pt-3 pb-2 text-sm font-semibold wrap-anywhere">
          {list.title}
        </h2>
        <ul className="space-y-2 px-3 pb-3">
          {cards.map((card) => (
            <li key={card.id}>
              <CardTile card={card} dateSettings={dateSettings} isCopy />
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
