// One line of the activity log: who did what, on which board and when. A click on the user or on
// the board shows only their changes.
import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { UserAvatar } from '@/components/UserAvatar'
import type { DateSettings } from '@/features/board-view/DueDate'
import { formatMoment } from '@/lib/dates'

import { describeActivity, type Names } from './activity-events'
import { withFilter, type FilterName } from './activity-params'
import type { Activity } from './admin-api'

export function ActivityRow({
  activity,
  names,
  dateSettings,
  params,
}: {
  activity: Activity
  names: Names
  dateSettings: DateSettings
  // The filters that are on now.
  params: URLSearchParams
}) {
  const { actor_id: actorId, board_id: boardId } = activity
  const actorName = (actorId && names[actorId]) ?? 'Deleted user'
  const boardName = (boardId && names[boardId]) ?? 'Deleted board'

  return (
    <li className="flex items-start gap-3 py-3">
      {/* The name is written next to it, so screen readers skip the circle. */}
      <span aria-hidden>
        <UserAvatar name={actorName} />
      </span>
      {/* wrap-anywhere: a very long title must not make the page wider. */}
      <div className="min-w-0 wrap-anywhere">
        <p>
          {actorId ? (
            <FilterLink
              params={params}
              name="actor_id"
              value={actorId}
              title={`Show only what ${actorName} did`}
            >
              {actorName}
            </FilterLink>
          ) : (
            <span className="font-semibold">{actorName}</span>
          )}{' '}
          {describeActivity(activity, names)}
        </p>
        <p className="text-sm text-muted-foreground">
          {boardId && (
            <>
              <FilterLink
                params={params}
                name="board_id"
                value={boardId}
                title={`Show only the board ${boardName}`}
              >
                {boardName}
              </FilterLink>
              {' · '}
            </>
          )}
          <time dateTime={activity.created_at}>
            {formatMoment(activity.created_at, dateSettings)}
          </time>
        </p>
      </div>
    </li>
  )
}

function FilterLink({
  params,
  name,
  value,
  title,
  children,
}: {
  params: URLSearchParams
  name: FilterName
  value: string
  title: string
  children: ReactNode
}) {
  return (
    <Link
      to={{ search: withFilter(params, name, value).toString() }}
      title={title}
      className="rounded-sm font-semibold underline-offset-4 outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
    >
      {children}
    </Link>
  )
}
