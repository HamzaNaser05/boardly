// What is inside the "Rename list" dialog (FR-LST-02).
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  DialogClose,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { FormField } from '@/features/auth/FormField'
import { notifySuccess } from '@/lib/notify'

import { renameList, type BoardList } from './board-view-api'
import { titleSchema, type TitleValues } from './title-schema'
import { boardKeys } from './useBoardView'

export function RenameListContent({
  list,
  onRenamed,
}: {
  list: BoardList
  onRenamed: () => void
}) {
  const queryClient = useQueryClient()

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<TitleValues>({
    resolver: zodResolver(titleSchema),
    defaultValues: { title: list.title },
  })

  const renameMutation = useMutation({
    mutationFn: (values: TitleValues) =>
      renameList(list.board_id, list.id, values),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: boardKeys.lists(list.board_id),
      })
      onRenamed()
      notifySuccess('List renamed.')
    },
  })

  return (
    <form
      noValidate
      onSubmit={(event) => {
        void handleSubmit((values) => renameMutation.mutate(values))(event)
      }}
      // Fills the window, so the buttons are at the bottom.
      className="flex grow flex-col gap-5"
    >
      <DialogHeader>
        <DialogTitle>Rename list</DialogTitle>
        <DialogDescription>
          Everyone on this board sees the new title.
        </DialogDescription>
      </DialogHeader>
      {renameMutation.isError && (
        <Alert variant="destructive">
          <AlertDescription>
            {authErrorMessage(renameMutation.error)}
          </AlertDescription>
        </Alert>
      )}
      <FormField
        id="rename-list-title"
        label="Title"
        autoComplete="off"
        error={errors.title?.message}
        {...register('title')}
      />
      <DialogFooter>
        <DialogClose asChild>
          <Button type="button" variant="outline">
            Cancel
          </Button>
        </DialogClose>
        <Button type="submit" disabled={renameMutation.isPending}>
          {renameMutation.isPending ? 'Saving...' : 'Save'}
        </Button>
      </DialogFooter>
    </form>
  )
}
