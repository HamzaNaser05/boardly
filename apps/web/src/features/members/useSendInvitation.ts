// Sends an invitation. Both the form and "Send again" use it.
import { useMutation, useQueryClient } from '@tanstack/react-query'

import { boardKeys } from '@/features/board-view/useBoardView'
import { notifySuccess } from '@/lib/notify'

import type { InviteValues } from './invite-schema'
import { sendInvitation } from './members-api'

export function useSendInvitation(boardId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (values: InviteValues) => sendInvitation(boardId, values),
    onSuccess: async (_, { email }) => {
      await queryClient.invalidateQueries({
        queryKey: boardKeys.invitations(boardId),
      })
      notifySuccess(`Invitation sent to ${email}.`)
    },
  })
}
