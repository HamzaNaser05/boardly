// The lists of a board, side by side. Cards can be dragged in and between them (FR-RT-01), and
// the lists can be dragged to change their order (FR-LST-04).
//
// dnd-kit does the dragging: it follows the pointer, tells us what is under it and moves the
// others out of the way. We decide what a drop means (move-card.ts, move-list.ts) and save it
// (useMoveCard.ts, useMoveList.ts).
import {
  closestCenter,
  DndContext,
  DragOverlay,
  MouseSensor,
  pointerWithin,
  TouchSensor,
  useSensor,
  useSensors,
  type Active,
  type Announcements,
  type CollisionDetection,
  type DragEndEvent,
  type DragOverEvent,
  type Over,
} from '@dnd-kit/core'
import {
  horizontalListSortingStrategy,
  SortableContext,
} from '@dnd-kit/sortable'
import { useState } from 'react'

import { AddList } from './AddList'
import type {
  Board,
  BoardCard,
  BoardList,
  PermissionKey,
} from './board-view-api'
import { CardTile } from './CardTile'
import type { DateSettings } from './DueDate'
import { groupCardsByList } from './group-cards'
import { ListColumn } from './ListColumn'
import { ListCopy } from './ListCopy'
import { LIST_WIDTH } from './list-width'
import {
  currentPlace,
  isSamePlace,
  moveCard,
  placeOver,
  type CardMove,
} from './move-card'
import { placeOverList } from './move-list'
import { useMoveCard } from './useMoveCard'
import { useMoveList } from './useMoveList'

// A drag starts only after the mouse has moved this many pixels, so a click
// still opens the card.
const MOUSE_DISTANCE_PX = 5
// On a touch screen, a drag starts after holding this long. A quick swipe scrolls.
const TOUCH_DELAY_MS = 250
// How far the finger may move while holding.
const TOUCH_TOLERANCE_PX = 5

// Decides what the dragged list or card is held over.
// - A list: the nearest list.
// - A card: first the list under the pointer (or the nearest one), then the nearest card in that
//   list. If the list is empty, the list itself.
const findTarget: CollisionDetection = (args) => {
  const lists = args.droppableContainers.filter((item) => isList(item))
  const inLists = { ...args, droppableContainers: lists }
  if (isList(args.active)) return closestCenter(inLists)

  const underPointer = pointerWithin(inLists)
  const [list] = underPointer.length > 0 ? underPointer : closestCenter(inLists)
  if (!list) return []

  const cards = args.droppableContainers.filter(
    (item) => !isList(item) && item.data.current?.listId === list.id,
  )
  if (cards.length === 0) return [list]
  return closestCenter({ ...args, droppableContainers: cards })
}

// Lists and cards both carry the ID of their list (see ListColumn). For a list it is its own ID.
function isList(item: Pick<Over | Active, 'id' | 'data'>) {
  return item.data.current?.listId === item.id
}

export function BoardLists({
  board,
  lists: savedLists,
  cards: savedCards,
  dateSettings,
}: {
  board: Board
  lists: BoardList[]
  cards: BoardCard[]
  dateSettings: DateSettings
}) {
  const { lists, move: saveList } = useMoveList(board.id, savedLists)
  const { cards: movedCards, move: saveCard } = useMoveCard(
    board.id,
    savedCards,
  )
  // The ID of the card or the list that is being dragged.
  const [draggedId, setDraggedId] = useState<string | null>(null)
  // Set when the dragged card is over another list: it is shown there before it is dropped.
  const [preview, setPreview] = useState<CardMove | null>(null)
  const sensors = useSensors(
    useSensor(MouseSensor, {
      activationConstraint: { distance: MOUSE_DISTANCE_PX },
    }),
    useSensor(TouchSensor, {
      activationConstraint: {
        delay: TOUCH_DELAY_MS,
        tolerance: TOUCH_TOLERANCE_PX,
      },
    }),
  )

  const cards = preview ? moveCard(movedCards, preview) : movedCards
  const cardsByList = groupCardsByList(cards)
  const draggedCard = cards.find((card) => card.id === draggedId)
  const draggedList = lists.find((list) => list.id === draggedId)
  // Only decides what is shown. The API checks every request again.
  const can = (key: PermissionKey) => board.permissions.includes(key)

  const stopDragging = () => {
    setDraggedId(null)
    setPreview(null)
  }

  // Only when the card enters another list. Inside one list, dnd-kit moves the cards itself.
  const handleDragOver = ({ over }: DragOverEvent) => {
    if (!over || !draggedCard) return
    const listId = listIdOf(over)
    if (listId === draggedCard.list_id) return
    setPreview(placeOver(cards, draggedCard, listId, cardIdOf(over)))
  }

  const handleDragEnd = ({ over }: DragEndEvent) => {
    stopDragging()
    if (!over) return
    if (draggedList) dropList(draggedList, over)
    if (draggedCard) dropCard(draggedCard, over)
  }

  // Dropped where it was: there is nothing to save. The same goes for a card.
  const dropList = (list: BoardList, over: Over) => {
    if (over.id === list.id) return
    saveList(placeOverList(lists, list.id, String(over.id)))
  }

  const dropCard = (card: BoardCard, over: Over) => {
    const cardBefore = movedCards.find((item) => item.id === card.id)
    if (!cardBefore) return
    const place = placeOver(cards, card, listIdOf(over), cardIdOf(over))
    if (isSamePlace(place, currentPlace(movedCards, cardBefore))) return
    saveCard(place)
  }

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={findTarget}
      accessibility={{ announcements: NO_ANNOUNCEMENTS }}
      onDragStart={({ active }) => setDraggedId(String(active.id))}
      onDragOver={handleDragOver}
      onDragEnd={handleDragEnd}
      onDragCancel={stopDragging}
    >
      {/* "relative" keeps the hidden screen reader texts of the columns inside this scroll
          area. Without it they make the whole page scroll sideways. */}
      <ul
        aria-label="Lists"
        className="relative flex min-h-0 grow gap-4 overflow-x-auto px-6 pb-6"
      >
        <SortableContext
          items={lists.map((list) => list.id)}
          strategy={horizontalListSortingStrategy}
        >
          {lists.map((list) => (
            <ListColumn
              key={list.id}
              list={list}
              cards={cardsByList.get(list.id) ?? []}
              dateSettings={dateSettings}
              canRename={can('list.update')}
              canDelete={can('list.delete')}
              canMove={can('list.update')}
              canAddCard={can('card.create')}
              canMoveCards={can('card.update')}
            />
          ))}
        </SortableContext>
        {can('list.create') && (
          <li className={LIST_WIDTH}>
            <AddList boardId={board.id} listCount={lists.length} />
          </li>
        )}
      </ul>
      {/* The copy of the card or the list that follows the pointer. */}
      <DragOverlay>
        {draggedCard && (
          <CardTile
            card={draggedCard}
            dateSettings={dateSettings}
            isCopy
            className="cursor-grabbing border-ring shadow-lg"
          />
        )}
        {draggedList && (
          <ListCopy
            list={draggedList}
            cards={cardsByList.get(draggedList.id) ?? []}
            dateSettings={dateSettings}
          />
        )}
      </DragOverlay>
    </DndContext>
  )
}

function listIdOf(over: Over): string {
  return String(over.data.current?.listId)
}

function cardIdOf(over: Over): string | null {
  return isList(over) ? null : String(over.id)
}

// dnd-kit reads out every step of a drag, with the IDs of the cards and lists. Dragging works
// only with a mouse or a finger for now, so there is nothing useful to say.
const NO_ANNOUNCEMENTS: Announcements = {
  onDragStart: () => undefined,
  onDragOver: () => undefined,
  onDragEnd: () => undefined,
  onDragCancel: () => undefined,
}
