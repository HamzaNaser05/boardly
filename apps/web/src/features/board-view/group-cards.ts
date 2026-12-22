import type { BoardCard } from './board-view-api'

// The API sends the cards of the whole board in one list. This splits them by the list they
// are in. The order is kept, so the cards of each list stay in order.
export function groupCardsByList(cards: BoardCard[]): Map<string, BoardCard[]> {
  const groups = new Map<string, BoardCard[]>()
  for (const card of cards) {
    const group = groups.get(card.list_id)
    if (group) group.push(card)
    else groups.set(card.list_id, [card])
  }
  return groups
}
