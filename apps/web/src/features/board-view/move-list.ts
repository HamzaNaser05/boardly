// Works out the order of the lists when one is moved. Only plain functions, like move-card.ts.
import type { BoardList } from './board-view-api'

// A place on the board: right after this list (null = first). It is what the API asks for.
export type ListMove = {
  listId: string
  afterListId: string | null
}

// Returns the lists with one list moved. If the list, or the one it goes after, is gone (someone
// deleted it), nothing changes: the API refuses such a move too.
export function moveList(lists: BoardList[], move: ListMove): BoardList[] {
  const list = lists.find((item) => item.id === move.listId)
  if (!list) return lists

  const others = lists.filter((item) => item.id !== move.listId)
  let index = 0
  if (move.afterListId !== null) {
    const afterIndex = others.findIndex((item) => item.id === move.afterListId)
    if (afterIndex === -1) return lists
    index = afterIndex + 1
  }
  return others.toSpliced(index, 0, list)
}

// Where a list goes when it is dropped over another one. It takes the place of that list: after
// it when moving to the right, before it when moving to the left.
export function placeOverList(
  lists: BoardList[],
  listId: string,
  overListId: string,
): ListMove {
  const others = lists.filter((item) => item.id !== listId)
  // The place of the other list, counted with the moving list still on the board.
  const index = lists.findIndex((item) => item.id === overListId)
  return { listId, afterListId: others[index - 1]?.id ?? null }
}
