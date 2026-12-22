import { describe, expect, it } from 'vitest'

import type { BoardList } from './board-view-api'
import { moveList, placeOverList } from './move-list'

const NOW = '2026-12-20T09:00:00Z'

// The ID of a list is also its title, so the tests are easy to read.
const LISTS: BoardList[] = ['A', 'B', 'C'].map((id) => ({
  id,
  board_id: 'board',
  title: id,
  created_at: NOW,
  updated_at: NOW,
}))

const order = (lists: BoardList[]) => lists.map((list) => list.id).join('')

describe('moveList', () => {
  it.each([
    ['C', null, 'CAB'],
    ['C', 'A', 'ACB'],
    ['A', 'B', 'BAC'],
    ['A', 'C', 'BCA'],
  ])('puts %s after %s', (listId, afterListId, expected) => {
    expect(order(moveList(LISTS, { listId, afterListId }))).toBe(expected)
    // The given lists are the ones in the cache, so they must not be changed.
    expect(order(LISTS)).toBe('ABC')
  })

  it.each([
    ['the list is gone', 'deleted', 'A'],
    ['the list to go after is gone', 'A', 'deleted'],
  ])('changes nothing when %s', (_, listId, afterListId) => {
    expect(moveList(LISTS, { listId, afterListId })).toBe(LISTS)
  })
})

describe('placeOverList', () => {
  // It takes the place of the other list: after it when moving right, before it when moving left.
  it.each([
    ['A', 'B', 'BAC'],
    ['A', 'C', 'BCA'],
    ['C', 'B', 'ACB'],
    ['C', 'A', 'CAB'],
  ])('%s over %s gives %s', (listId, overListId, expected) => {
    const place = placeOverList(LISTS, listId, overListId)
    expect(order(moveList(LISTS, place))).toBe(expected)
  })
})
