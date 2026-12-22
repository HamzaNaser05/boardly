import { useQuery } from '@tanstack/react-query'

import { getMyBoards } from './boards-api'

export const MY_BOARDS_KEY = ['boards'] as const

// The logged-in user's boards, from GET /boards.
export function useMyBoards() {
  return useQuery({
    queryKey: MY_BOARDS_KEY,
    queryFn: ({ signal }) => getMyBoards(signal),
  })
}
