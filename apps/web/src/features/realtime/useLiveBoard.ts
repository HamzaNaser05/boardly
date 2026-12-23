// Keeps an open board up to date with what others change (FR-RT-04, FR-RT-08, FR-RT-09).
//
// An event only tells us WHAT to load again. We do not put its data on the screen ourselves:
// the API's answer is always right, whatever the order in which events arrive.
import { useQueryClient, type QueryKey } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'

import { useBoardHome } from '@/features/board-view/board-home'
import { boardKeys, leavePageKey } from '@/features/board-view/useBoardView'
import { notifyInfo } from '@/lib/notify'

import { connectToBoard, type BoardEvent } from './live-connection'

export type LiveState = 'connecting' | 'live' | 'reconnecting'

function partsToReload({ event, board_id, payload }: BoardEvent): QueryKey[] {
  switch (event) {
    case 'card.created':
    case 'card.updated':
    case 'card.moved':
    case 'card.deleted':
      return [boardKeys.cards(board_id)]
    case 'list.created':
    case 'list.updated':
    case 'list.moved':
      return [boardKeys.lists(board_id)]
    case 'list.deleted':
      // Its cards are gone too.
      return [boardKeys.lists(board_id), boardKeys.cards(board_id)]
    case 'board.updated':
      return [boardKeys.board(board_id)]
    case 'comment.created':
    case 'comment.updated':
    case 'comment.deleted':
      // Only the comments of that card, and only if its window is open now.
      return [boardKeys.comments(board_id, String(payload.card_id))]
    default:
      // The members changed, or an event from a later milestone. A new role changes the board's
      // permissions too, and a removed member is gone from the cards, so load everything.
      return [boardKeys.all(board_id)]
  }
}

// Connects once the board is on the screen (`isLoaded`), so for a board that does not exist
// the page shows "Board not found" and nothing is opened.
export function useLiveBoard(boardId: string, isLoaded: boolean): LiveState {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { path: home } = useBoardHome()
  const [state, setState] = useState<LiveState>('connecting')

  useEffect(() => {
    if (!isLoaded) return

    const reload = (queryKey: QueryKey) =>
      void queryClient.invalidateQueries({ queryKey })

    const leave = async (message: string) => {
      disconnect()
      // The user deleted or left the board on this page: useLeavePage.ts does the rest.
      const mutationKey = leavePageKey(boardId)
      if (queryClient.isMutating({ mutationKey }) > 0) return
      // Leave the page first, then forget the board, so the page does not ask for it again.
      await navigate(home, { replace: true })
      queryClient.removeQueries({ queryKey: boardKeys.all(boardId) })
      notifyInfo(message)
    }

    const disconnect = connectToBoard(boardId, {
      onReady: () => {
        setState('live')
        // Something may have changed before we were listening.
        reload(boardKeys.all(boardId))
      },
      onEvent: (event) => {
        if (event.event === 'board.deleted')
          void leave('This board was deleted.')
        else partsToReload(event).forEach(reload)
      },
      onLost: () => setState('reconnecting'),
      onGone: () => void leave('This board is no longer available.'),
    })

    return () => {
      disconnect()
      setState('connecting')
    }
  }, [boardId, home, isLoaded, navigate, queryClient])

  return state
}
