// The filters of the activity log: a dropdown for the type of change, and a label for the user
// and the board that were clicked in a row, each with a button to remove it.
import { XIcon } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'

import { EVENT_SECTIONS, type Names } from './activity-events'
import { withFilter } from './activity-params'
import type { ActivityFilters } from './admin-api'

// Radix does not allow an empty text as a value.
const ALL_EVENTS = 'all'

export function ActivityFilterBar({
  filters,
  names,
  params,
  onChange,
}: {
  filters: ActivityFilters
  // Undefined while the first rows load.
  names: Names | undefined
  params: URLSearchParams
  onChange: (params: URLSearchParams) => void
}) {
  const { actorId, boardId, event = ALL_EVENTS } = filters

  return (
    <div className="flex flex-wrap items-end gap-x-4 gap-y-3">
      <div className="w-full space-y-2 sm:w-72">
        <Label htmlFor="activity-event">Type of change</Label>
        <Select
          value={event}
          onValueChange={(value) =>
            onChange(
              withFilter(params, 'event', value === ALL_EVENTS ? null : value),
            )
          }
        >
          <SelectTrigger id="activity-event" className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent position="popper">
            <SelectGroup>
              <SelectItem value={ALL_EVENTS}>All changes</SelectItem>
            </SelectGroup>
            {EVENT_SECTIONS.map(({ title, Icon, events }) => (
              <SelectGroup key={title}>
                <SelectLabel className="flex items-center gap-2 pt-3 text-base font-semibold text-foreground">
                  <Icon aria-hidden className="size-4" />
                  {title}
                </SelectLabel>
                {events.map(({ event, label }) => (
                  // pl-8: starts under the title, not under its icon.
                  <SelectItem key={event} value={event} className="pl-8">
                    {label}
                  </SelectItem>
                ))}
              </SelectGroup>
            ))}
          </SelectContent>
        </Select>
      </div>
      {actorId && (
        <ActiveFilter
          text={`User: ${names ? (names[actorId] ?? 'Deleted user') : '...'}`}
          onRemove={() => onChange(withFilter(params, 'actor_id', null))}
        />
      )}
      {boardId && (
        <ActiveFilter
          text={`Board: ${names ? (names[boardId] ?? 'Unknown board') : '...'}`}
          onRemove={() => onChange(withFilter(params, 'board_id', null))}
        />
      )}
    </div>
  )
}

// The whole label is the button, so it is easy to hit on a phone.
function ActiveFilter({
  text,
  onRemove,
}: {
  text: string
  onRemove: () => void
}) {
  return (
    <Button
      variant="secondary"
      className="max-w-full"
      title="Remove this filter"
      aria-label={`${text} (remove this filter)`}
      onClick={onRemove}
    >
      <span className="truncate">{text}</span>
      <XIcon aria-hidden />
    </Button>
  )
}
