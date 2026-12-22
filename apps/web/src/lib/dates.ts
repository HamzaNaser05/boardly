// Dates on screen. A due date from the API is a day with no time, as "2027-01-15".
// It is handled as text on purpose: `new Date("2027-01-15")` means midnight UTC, which is
// still the 14th in America.
import type { Settings } from '@/features/settings/settings-options'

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

// Overdue starts the day after the due date, in the user's time zone (FR-CRD-05).
// Dates written as year-month-day sort correctly as plain text, so "<" is enough.
export function isOverdue(dueDate: string, timeZone: string, now?: Date) {
  return dueDate < dayIn(timeZone, now)
}
