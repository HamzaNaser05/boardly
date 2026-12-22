// One card in a list: its title, due date and the people assigned to it.
import { CalendarIcon } from 'lucide-react'

import { UserAvatar } from '@/components/UserAvatar'
import { Badge } from '@/components/ui/badge'
import type { Settings } from '@/features/settings/settings-options'
import { formatDay, isOverdue } from '@/lib/dates'

import type { BoardCard } from './board-view-api'

// The two settings a due date depends on.
export type DateSettings = Pick<Settings, 'date_format' | 'time_zone'>

export function CardTile({
  card,
  dateSettings,
}: {
  card: BoardCard
  dateSettings: DateSettings
}) {
  const hasFooter = card.due_date !== null || card.assignees.length > 0

  return (
    <article className="space-y-2 rounded-lg border bg-card p-3 text-sm shadow-xs">
      <h3 className="wrap-anywhere">{card.title}</h3>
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

// The word changes too, not only the color: color alone is not enough (WCAG).
function DueDate({
  dueDate,
  dateSettings,
}: {
  dueDate: string
  dateSettings: DateSettings
}) {
  const overdue = isOverdue(dueDate, dateSettings.time_zone)
  return (
    <Badge variant={overdue ? 'destructive' : 'secondary'}>
      <CalendarIcon aria-hidden />
      {overdue ? 'Overdue' : 'Due'}{' '}
      {formatDay(dueDate, dateSettings.date_format)}
    </Badge>
  )
}
