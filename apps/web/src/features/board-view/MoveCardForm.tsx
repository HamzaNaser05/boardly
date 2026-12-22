// Moves a card without dragging: the user picks a list and a place in it (FR-RT-10).
// It is for people who cannot drag, and for a list that is far away on a wide board.
import { useState } from 'react'

import { OptionSelect } from '@/components/OptionSelect'
import { Button } from '@/components/ui/button'

import type { BoardCard, BoardList } from './board-view-api'
import {
  currentPlace,
  currentPosition,
  isSamePlace,
  lastPosition,
  placeAt,
  type CardMove,
} from './move-card'

export function MoveCardForm({
  card,
  lists,
  cards,
  onMove,
  onClose,
}: {
  card: BoardCard
  lists: BoardList[]
  cards: BoardCard[]
  onMove: (move: CardMove) => void
  onClose: () => void
}) {
  const [listId, setListId] = useState(card.list_id)
  // null = not chosen yet: then we suggest a place.
  const [chosenPosition, setChosenPosition] = useState<number | null>(null)

  const isSameList = listId === card.list_id
  const current = currentPosition(cards, card)
  const last = lastPosition(cards, card, listId)
  const suggested = isSameList ? current : last
  // Never past the end: the list can get shorter while the form is open.
  const position = Math.min(chosenPosition ?? suggested, last)

  const positions = Array.from({ length: last }, (_, index) => index + 1)

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        const place = placeAt(cards, card, listId, position)
        if (!isSamePlace(place, currentPlace(cards, card))) onMove(place)
        onClose()
      }}
      className="space-y-3"
    >
      <OptionSelect
        id="move-list"
        label="Move to list"
        value={listId}
        options={lists.map((list) => [list.id, list.title])}
        onChange={(newListId) => {
          setListId(newListId)
          setChosenPosition(null)
        }}
        className="sm:w-full"
        autoFocus
      />
      <OptionSelect
        id="move-position"
        label="Position"
        value={String(position)}
        options={positions.map((item) => [
          String(item),
          isSameList && item === current ? `${item} (current)` : String(item),
        ])}
        onChange={(value) => setChosenPosition(Number(value))}
        className="sm:w-full"
      />
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="sm">
          Move
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onClose}>
          Cancel
        </Button>
      </div>
    </form>
  )
}
