// Makes one card of a list draggable, and a place where another card can be dropped.
import { useSortable } from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'

import { cn } from '@/lib/utils'

import type { BoardCard } from './board-view-api'
import { CardTile } from './CardTile'
import type { DateSettings } from './DueDate'

export function SortableCard({
  card,
  dateSettings,
  canMove,
}: {
  card: BoardCard
  dateSettings: DateSettings
  canMove: boolean
}) {
  // useSortable also gives "attributes" (role="button" and a tab stop). We leave them out: the
  // card is already a link, and dragging with the keyboard is not built yet.
  const { setNodeRef, listeners, transform, transition, isDragging } =
    useSortable({
      id: card.id,
      data: { listId: card.list_id },
      disabled: !canMove,
    })

  return (
    <div
      ref={setNodeRef}
      // Moves the card out of the way while another one is dragged over it.
      style={{ transform: CSS.Translate.toString(transform), transition }}
      // While it is dragged, a pale card marks the place where it will land.
      className={cn(isDragging && 'opacity-40')}
      {...listeners}
    >
      <CardTile card={card} dateSettings={dateSettings} />
    </div>
  )
}
