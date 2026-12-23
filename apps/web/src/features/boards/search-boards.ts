import type { BoardListItem } from './boards-api'

// The boards with these words in the title or the description, ignoring capitals. An empty
// search finds every board.
export function searchBoards(
  boards: BoardListItem[],
  search: string,
): BoardListItem[] {
  const words = search.trim().toLowerCase()
  return boards.filter((board) =>
    [board.title, board.description ?? ''].some((text) =>
      text.toLowerCase().includes(words),
    ),
  )
}
