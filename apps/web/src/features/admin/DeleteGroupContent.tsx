// What is inside the "Delete group?" question (FR-ADM-03).
import { ConfirmContent } from '@/components/ConfirmContent'

import { deleteGroup, type Group } from './admin-api'
import { useGroupChange } from './useGroupChange'

export function DeleteGroupContent({
  group,
  onDeleted,
}: {
  group: Group
  onDeleted: () => void
}) {
  const deleteMutation = useGroupChange({
    save: () => deleteGroup(group.id),
    message: () => 'Group deleted.',
    onSaved: onDeleted,
  })

  return (
    <ConfirmContent
      title={`Delete the group "${group.name}"?`}
      action="Delete group"
      onConfirm={() => deleteMutation.mutate()}
      isPending={deleteMutation.isPending}
      error={deleteMutation.error}
    >
      This works only when nobody has the group any more. It cannot be undone.
    </ConfirmContent>
  )
}
