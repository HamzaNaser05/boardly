import { describe, expect, it } from 'vitest'

import type { BoardListItem } from './boards-api'
import { searchBoards } from './search-boards'

function board(title: string, description: string | null): BoardListItem {
  return {
    id: title,
    owner_id: 'owner',
    title,
    description,
    created_at: '2026-12-01T09:00:00Z',
    updated_at: '2026-12-01T09:00:00Z',
    role: 'owner',
  }
}

const boards = [
  board('Roadmap', 'Plans for the year'),
  board('Holiday', null),
  board('Shopping', 'Food for the holiday'),
]

const find = (search: string) =>
  searchBoards(boards, search).map(({ title }) => title)

describe('searchBoards', () => {
  it('looks in the title and the description, ignoring capitals', () => {
    expect(find('ROAD')).toEqual(['Roadmap'])
    expect(find('holiday')).toEqual(['Holiday', 'Shopping'])
  })

  it('ignores spaces around the words', () => {
    expect(find('  roadmap ')).toEqual(['Roadmap'])
  })

  it('finds every board when the search is empty', () => {
    expect(find('  ')).toHaveLength(boards.length)
  })

  it('finds nothing when no board matches', () => {
    expect(find('zebra')).toEqual([])
  })
})
