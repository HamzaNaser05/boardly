import { describe, expect, it } from 'vitest'

import { formatDay, formatMoment, isOverdue, dayIn } from './dates'

describe('formatDay', () => {
  it('uses the format the user chose', () => {
    expect(formatDay('2027-01-15', 'DD/MM/YYYY')).toBe('15/01/2027')
    expect(formatDay('2027-01-15', 'MM/DD/YYYY')).toBe('01/15/2027')
    expect(formatDay('2027-01-15', 'YYYY-MM-DD')).toBe('2027-01-15')
  })
})

// At this moment it is already the 16th in Amman (UTC+3) and still the 15th in New York.
const LATE_EVENING_UTC = new Date('2027-01-15T22:30:00Z')

describe('dayIn', () => {
  it('gives the day of that time zone, not of the computer', () => {
    expect(dayIn('UTC', LATE_EVENING_UTC)).toBe('2027-01-15')
    expect(dayIn('Asia/Amman', LATE_EVENING_UTC)).toBe('2027-01-16')
    expect(dayIn('America/New_York', LATE_EVENING_UTC)).toBe('2027-01-15')
  })
})

describe('formatMoment', () => {
  it('uses the time zone and the date format of the user', () => {
    const iso = LATE_EVENING_UTC.toISOString()
    expect(
      formatMoment(iso, { time_zone: 'UTC', date_format: 'DD/MM/YYYY' }),
    ).toBe('15/01/2027 22:30')
    // Already the next day there, and midnight is 00 and not 24.
    expect(
      formatMoment('2027-01-15T21:05:00Z', {
        time_zone: 'Asia/Amman',
        date_format: 'YYYY-MM-DD',
      }),
    ).toBe('2027-01-16 00:05')
  })
})

describe('isOverdue', () => {
  it('is not overdue on the due date itself, only from the day after', () => {
    expect(isOverdue('2027-01-14', 'UTC', LATE_EVENING_UTC)).toBe(true)
    expect(isOverdue('2027-01-15', 'UTC', LATE_EVENING_UTC)).toBe(false)
    expect(isOverdue('2027-01-16', 'UTC', LATE_EVENING_UTC)).toBe(false)
  })

  it('depends on the time zone of the user', () => {
    expect(isOverdue('2027-01-15', 'Asia/Amman', LATE_EVENING_UTC)).toBe(true)
    expect(isOverdue('2027-01-15', 'America/New_York', LATE_EVENING_UTC)).toBe(
      false,
    )
  })
})
