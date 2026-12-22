// The ID of a card's link on the page. When the card window closes, the keyboard focus goes
// back to this link.
export function cardLinkId(cardId: string) {
  return `card-link-${cardId}`
}

// What a card's link tells the card window: the board is the page right before it in the
// browser's history. It is missing when the window was opened from a shared link.
export type CardLinkState = { fromBoard: true }
