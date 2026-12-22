// Leaves the board page for good, after the user left the board or it was deleted.
import { useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router'

import { MY_BOARDS_KEY } from '@/features/boards/useMyBoards'

import { boardKeys } from './useBoardView'

export function useLeavePage(boardId: string) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  return async () => {
    void queryClient.invalidateQueries({ queryKey: MY_BOARDS_KEY })
    // Leave the page first, then forget the board. The other way round, the open page would ask
    // the API for a board that the user cannot see any more.
    await navigate('/boards')
    queryClient.removeQueries({ queryKey: boardKeys.all(boardId) })
  }
}
