// One card in a list: its title, due date and the people assigned to it. Clicking it opens the
// card window.
import { Link } from 'react-router'

import { UserAvatar } from '@/components/UserAvatar'

import type { BoardCard } from './board-view-api'
import { cardLinkId, type CardLinkState } from './card-link'
import { DueDate, type DateSettings } from './DueDate'

export function CardTile({
  card,
  dateSettings,
}: {
  card: BoardCard
  dateSettings: DateSettings
}) {
  const hasFooter = card.due_date !== null || card.assignees.length > 0

  return (
    <article className="relative space-y-2 rounded-lg border bg-card p-3 text-sm shadow-xs hover:border-ring">
      <h3 className="wrap-anywhere">
        {/* "after:absolute after:inset-0" stretches the link over the whole card, so a click
            anywhere opens it, while screen readers read only the title as the link. */}
        <Link
          id={cardLinkId(card.id)}
          to={`/boards/${card.board_id}/cards/${card.id}`}
          state={{ fromBoard: true } satisfies CardLinkState}
          className="outline-none after:absolute after:inset-0 after:rounded-lg focus-visible:after:ring-2 focus-visible:after:ring-ring focus-visible:after:ring-inset"
        >
          {card.title}
        </Link>
      </h3>
      {hasFooter && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          {card.due_date && (
            <DueDate dueDate={card.due_date} dateSettings={dateSettings} />
          )}
          {card.assignees.length > 0 && (
            <ul
              aria-label="Assigned to"
              className="ml-auto flex flex-wrap gap-1"
            >
              {card.assignees.map((user) => (
                <li key={user.id}>
                  <UserAvatar name={user.display_name} size="sm" />
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </article>
  )
}
