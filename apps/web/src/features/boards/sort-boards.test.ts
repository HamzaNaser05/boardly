import { describe, expect, it } from 'vitest'

import type { BoardListItem } from './boards-api'
import { sortBoards } from './sort-boards'

function board(title: string, created: string, updated: string): BoardListItem {
  return {
    id: title,
    owner_id: 'owner',
    title,
    description: null,
    created_at: created,
    updated_at: updated,
    role: 'owner',
  }
}

const boards = [
  board('Sprint 10', '2026-12-01T09:00:00Z', '2026-12-05T09:00:00Z'),
  board('apples', '2026-12-03T09:00:00Z', '2026-12-03T09:00:00Z'),
  board('Sprint 2', '2026-12-02T09:00:00Z', '2026-12-09T09:00:00Z'),
  board('Bananas', '2026-12-04T09:00:00Z', '2026-12-04T09:00:00Z'),
]

const titles = (sorted: BoardListItem[]) => sorted.map(({ title }) => title)

describe('sortBoards', () => {
  it('puts the most recently changed board first', () => {
    expect(titles(sortBoards(boards, 'last_activity'))).toEqual([
      'Sprint 2',
      'Sprint 10',
      'Bananas',
      'apples',
    ])
  })

  it('sorts by name, ignoring capitals and counting numbers as numbers', () => {
    expect(titles(sortBoards(boards, 'name'))).toEqual([
      'apples',
      'Bananas',
      'Sprint 2',
      'Sprint 10',
    ])
  })

  it('puts the newest board first', () => {
    expect(titles(sortBoards(boards, 'created'))).toEqual([
      'Bananas',
      'apples',
      'Sprint 2',
      'Sprint 10',
    ])
  })

  it('does not change the list it was given', () => {
    const before = titles(boards)
    sortBoards(boards, 'name')
    expect(titles(boards)).toEqual(before)
  })
})
