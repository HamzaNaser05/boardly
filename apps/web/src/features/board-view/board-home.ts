// Where the link at the top of a board leads, and where the user goes when the board is gone.
// Normally the dashboard. An admin who opened the board from the list of every board goes back to
// that list, because their dashboard does not have this board.
//
// It travels in the browser's navigation state, like return-to.ts, so it stays after a reload and
// is not in the address that people share.
import { useLocation } from 'react-router'

export type BoardLinkState = {
  // The address of the admin list, with its search.
  adminList?: string
}

export function useBoardHome(): { path: string; label: string } {
  const state = useLocation().state as BoardLinkState | null
  return state?.adminList
    ? { path: state.adminList, label: 'All boards' }
    : { path: '/boards', label: 'Your boards' }
}
