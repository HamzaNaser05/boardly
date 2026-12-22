import { describe, expect, it } from 'vitest'

import { formatDay, isOverdue, todayIn } from './dates'

describe('formatDay', () => {
  it('uses the format the user chose', () => {
    expect(formatDay('2027-01-15', 'DD/MM/YYYY')).toBe('15/01/2027')
    expect(formatDay('2027-01-15', 'MM/DD/YYYY')).toBe('01/15/2027')
    expect(formatDay('2027-01-15', 'YYYY-MM-DD')).toBe('2027-01-15')
  })
})

// At this moment it is already the 16th in Amman (UTC+3) and still the 15th in New York.
const LATE_EVENING_UTC = new Date('2027-01-15T22:30:00Z')

describe('todayIn', () => {
  it('gives the day of that time zone, not of the computer', () => {
    expect(todayIn('UTC', LATE_EVENING_UTC)).toBe('2027-01-15')
    expect(todayIn('Asia/Amman', LATE_EVENING_UTC)).toBe('2027-01-16')
    expect(todayIn('America/New_York', LATE_EVENING_UTC)).toBe('2027-01-15')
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
