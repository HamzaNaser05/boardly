import { describe, expect, it } from 'vitest'

import type { BoardCard } from './board-view-api'
import { currentPlace, isSamePlace, moveCard, placeOver } from './move-card'

const NOW = '2026-12-20T09:00:00Z'

// The ID of a card is also its title, so the tests are easy to read.
function card(id: string, listId: string): BoardCard {
  return {
    id,
    list_id: listId,
    board_id: 'board',
    title: id,
    description: null,
    due_date: null,
    version: 1,
    assignees: [],
    created_at: NOW,
    updated_at: NOW,
  }
}

// To do: A, B, C. Done: X, Y. The API may mix the lists: only the order inside each one counts.
const CARDS = [
  card('A', 'todo'),
  card('X', 'done'),
  card('B', 'todo'),
  card('Y', 'done'),
  card('C', 'todo'),
]

function find(id: string) {
  const found = CARDS.find((item) => item.id === id)
  if (!found) throw new Error(`No card ${id}`)
  return found
}

function idsIn(cards: BoardCard[], listId: string) {
  return cards
    .filter((item) => item.list_id === listId)
    .map((item) => item.id)
    .join('')
}

describe('moveCard', () => {
  it.each([
    ['A', 'todo', 'B', 'BAC', 'XY'],
    ['A', 'todo', 'C', 'BCA', 'XY'],
    ['C', 'todo', null, 'CAB', 'XY'],
    ['B', 'done', 'X', 'AC', 'XBY'],
    ['B', 'done', null, 'AC', 'BXY'],
    ['B', 'done', 'Y', 'AC', 'XYB'],
  ])('puts %s in "%s" after %s', (cardId, listId, afterCardId, todo, done) => {
    const moved = moveCard(CARDS, { cardId, listId, afterCardId })

    expect([idsIn(moved, 'todo'), idsIn(moved, 'done')]).toEqual([todo, done])
    // The given cards are the ones in the cache, so they must not be changed.
    expect(idsIn(CARDS, 'todo')).toBe('ABC')
  })

  it('can fill an empty list', () => {
    const moved = moveCard(CARDS, {
      cardId: 'B',
      listId: 'empty',
      afterCardId: null,
    })
    expect(idsIn(moved, 'empty')).toBe('B')
  })

  it.each([
    ['the card is gone', 'deleted', 'A'],
    ['the card to go after is gone', 'B', 'deleted'],
    ['the card to go after is now in another list', 'B', 'X'],
  ])('changes nothing when %s', (_, cardId, afterCardId) => {
    expect(moveCard(CARDS, { cardId, listId: 'todo', afterCardId })).toBe(CARDS)
  })
})

describe('placeOver', () => {
  it.each([
    // In its own list it takes the place of the other card: after it when moving down,
    // before it when moving up.
    ['A', 'todo', 'B', 'BAC'],
    ['A', 'todo', 'C', 'BCA'],
    ['C', 'todo', 'B', 'ACB'],
    ['C', 'todo', 'A', 'CAB'],
    ['B', 'todo', 'B', 'ABC'],
    // In another list it goes before the other card.
    ['B', 'done', 'X', 'BXY'],
    ['B', 'done', 'Y', 'XBY'],
    ['B', 'empty', null, 'B'],
  ])('%s in "%s" over %s gives %s', (cardId, listId, overCardId, expected) => {
    const place = placeOver(CARDS, find(cardId), listId, overCardId)
    expect(idsIn(moveCard(CARDS, place), listId)).toBe(expected)
  })
})

describe('currentPlace', () => {
  it('is the card before it in the same list, or null for the first', () => {
    expect(currentPlace(CARDS, find('Y'))).toEqual({
      cardId: 'Y',
      listId: 'done',
      afterCardId: 'X',
    })
    expect(currentPlace(CARDS, find('A')).afterCardId).toBeNull()
  })

  it('is the same place when a card is dropped on itself', () => {
    const b = find('B')
    const dropped = placeOver(CARDS, b, 'todo', 'B')
    expect(isSamePlace(dropped, currentPlace(CARDS, b))).toBe(true)
  })
})
