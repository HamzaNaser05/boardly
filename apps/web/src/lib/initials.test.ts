import { describe, expect, it } from 'vitest'

import { getInitials } from '@/lib/initials'

describe('getInitials', () => {
  it('uses the first letter of the first and last name', () => {
    expect(getInitials('Hamza Naser')).toBe('HN')
  })

  it('uses the first and last word when there are more than two', () => {
    expect(getInitials('Mary Jane Watson')).toBe('MW')
  })

  it('uses the first and last letter of a one-word name', () => {
    expect(getInitials('Sara')).toBe('SA')
  })

  it('ignores extra spaces', () => {
    expect(getInitials('  Hamza    Naser  ')).toBe('HN')
    expect(getInitials('  Sara  ')).toBe('SA')
  })

  it('returns capital letters for lowercase names', () => {
    expect(getInitials('hamza naser')).toBe('HN')
    expect(getInitials('sara')).toBe('SA')
  })

  it('repeats the letter of a one-letter name', () => {
    expect(getInitials('A')).toBe('AA')
  })

  it('returns an empty string for an empty name', () => {
    expect(getInitials('')).toBe('')
    expect(getInitials('   ')).toBe('')
  })
})
