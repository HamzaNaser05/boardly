// A due date in the user's format, marked when it is overdue (FR-CRD-05).
import { CalendarIcon } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import type { Settings } from '@/features/settings/settings-options'
import { formatDay, isOverdue } from '@/lib/dates'

// The two settings a due date depends on.
export type DateSettings = Pick<Settings, 'date_format' | 'time_zone'>

// The word changes too, not only the color: color alone is not enough (WCAG).
export function DueDate({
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
