// Dates on screen. A due date from the API is a day with no time, as "2027-01-15".
// It is handled as text on purpose: `new Date("2027-01-15")` means midnight UTC, which is
// still the 14th in America.
import type { Settings } from '@/features/settings/settings-options'

// The API's own defaults, used only if the settings could not be loaded.
export const DEFAULT_DATE_SETTINGS: Pick<
  Settings,
  'date_format' | 'time_zone'
> = {
  date_format: 'DD/MM/YYYY',
  time_zone: 'UTC',
}

// "2027-01-15" in the format the user chose in Settings.
export function formatDay(day: string, format: Settings['date_format']) {
  const [year, month, date] = day.split('-')
  return format.replace('YYYY', year).replace('MM', month).replace('DD', date)
}

// The day of a moment in a time zone, as "2027-01-15". Without a moment: today.
export function dayIn(timeZone: string, moment = new Date()): string {
  // The Swedish way of writing a date is exactly year-month-day.
  return new Intl.DateTimeFormat('sv-SE', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(moment)
}

// A moment from the API ("2026-12-23T11:05:00Z") as the day and time in the user's time zone and
// date format: "23/12/2026 14:05".
export function formatMoment(
  iso: string,
  settings: Pick<Settings, 'date_format' | 'time_zone'>,
): string {
  const moment = new Date(iso)
  const time = new Intl.DateTimeFormat('en-GB', {
    timeZone: settings.time_zone,
    hour: '2-digit',
    minute: '2-digit',
  }).format(moment)
  const day = dayIn(settings.time_zone, moment)
  return `${formatDay(day, settings.date_format)} ${time}`
}

// Overdue starts the day after the due date, in the user's time zone (FR-CRD-05).
// Dates written as year-month-day sort correctly as plain text, so "<" is enough.
export function isOverdue(dueDate: string, timeZone: string, now?: Date) {
  return dueDate < dayIn(timeZone, now)
}
