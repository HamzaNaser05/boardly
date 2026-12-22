// Works out where cards go when they are moved. Only plain functions, no React and no dnd-kit,
// so every case is easy to test.
import type { BoardCard } from './board-view-api'

// A place on the board: in this list, right after this card (null = first in the list).
// It is what the API asks for. The API calculates the position number, never the browser.
export type CardMove = {
  cardId: string
  listId: string
  afterCardId: string | null
}

// Returns the cards with one card moved. If the card, or the one it goes after, is gone (someone
// deleted or moved it), nothing changes: the API refuses such a move too.
export function moveCard(cards: BoardCard[], move: CardMove): BoardCard[] {
  const card = cards.find((item) => item.id === move.cardId)
  if (!card) return cards

  const others = cards.filter((item) => item.id !== move.cardId)
  let index = 0 // First on the board is also first in its list.
  if (move.afterCardId !== null) {
    const afterIndex = others.findIndex(
      (item) => item.id === move.afterCardId && item.list_id === move.listId,
    )
    if (afterIndex === -1) return cards
    index = afterIndex + 1
  }
  return others.toSpliced(index, 0, { ...card, list_id: move.listId })
}

// Where a card is now, written as a move.
export function currentPlace(cards: BoardCard[], card: BoardCard): CardMove {
  const ids = cardIdsOf(cards, card.list_id)
  return {
    cardId: card.id,
    listId: card.list_id,
    afterCardId: ids[ids.indexOf(card.id) - 1] ?? null,
  }
}

// Where a card goes when it is held over another card of the list `listId`. It takes the place
// of that card. overCardId is null when the list has no cards.
export function placeOver(
  cards: BoardCard[],
  card: BoardCard,
  listId: string,
  overCardId: string | null,
): CardMove {
  const ids = cardIdsOf(cards, listId)
  const others = otherCardIds(cards, card, listId)
  // The place of the other card, counted with the moving card still in the list. So moving
  // down puts it after that card, and moving up puts it before.
  const index = overCardId === null ? 0 : ids.indexOf(overCardId)
  return {
    cardId: card.id,
    listId,
    afterCardId: others[index - 1] ?? null,
  }
}

// The first place in a list is 1, as the user sees it in the card window.
const FIRST_POSITION = 1

// The place of a card in its own list: 1, 2, 3...
export function currentPosition(cards: BoardCard[], card: BoardCard): number {
  return cardIdsOf(cards, card.list_id).indexOf(card.id) + FIRST_POSITION
}

// The last place the card can take in the list `listId`: after all the other cards there.
export function lastPosition(
  cards: BoardCard[],
  card: BoardCard,
  listId: string,
): number {
  return otherCardIds(cards, card, listId).length + FIRST_POSITION
}

// Where a card goes when the user picks a list and a place in it.
export function placeAt(
  cards: BoardCard[],
  card: BoardCard,
  listId: string,
  position: number,
): CardMove {
  const index = position - FIRST_POSITION
  return {
    cardId: card.id,
    listId,
    afterCardId: otherCardIds(cards, card, listId)[index - 1] ?? null,
  }
}

export function isSamePlace(a: CardMove, b: CardMove): boolean {
  return a.listId === b.listId && a.afterCardId === b.afterCardId
}

function cardIdsOf(cards: BoardCard[], listId: string): string[] {
  return cards.filter((card) => card.list_id === listId).map((card) => card.id)
}

// The cards of a list without the one that moves.
function otherCardIds(
  cards: BoardCard[],
  card: BoardCard,
  listId: string,
): string[] {
  return cardIdsOf(cards, listId).filter((id) => id !== card.id)
}
