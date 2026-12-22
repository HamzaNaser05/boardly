// The "Add list" button after the last list. It opens a small form in the same place, which
// stays open after saving, so several lists can be added one after the other (FR-LST-01).
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { PlusIcon } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useForm } from 'react-hook-form'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { FormField } from '@/features/auth/FormField'

import { createList } from './board-view-api'
import { listSchema, type ListValues } from './list-schemas'
import { boardKeys } from './useBoardView'

export function AddList({
  boardId,
  listCount,
}: {
  boardId: string
  listCount: number
}) {
  const [isOpen, setIsOpen] = useState(false)
  // True only after the form was closed, so the focus goes back to the button then, and not
  // when the page opens.
  const [wasClosed, setWasClosed] = useState(false)

  if (!isOpen) {
    return (
      <Button
        variant="outline"
        className="w-full justify-start"
        autoFocus={wasClosed}
        onClick={() => setIsOpen(true)}
      >
        <PlusIcon aria-hidden />
        Add list
      </Button>
    )
  }
  return (
    <AddListForm
      boardId={boardId}
      listCount={listCount}
      onClose={() => {
        setIsOpen(false)
        setWasClosed(true)
      }}
    />
  )
}

function AddListForm({
  boardId,
  listCount,
  onClose,
}: {
  boardId: string
  listCount: number
  onClose: () => void
}) {
  const queryClient = useQueryClient()
  const formRef = useRef<HTMLFormElement>(null)

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<ListValues>({
    resolver: zodResolver(listSchema),
    defaultValues: { title: '' },
  })

  const createMutation = useMutation({
    mutationFn: (values: ListValues) => createList(boardId, values),
    onSuccess: async () => {
      // Wait until the new list is on the page, then empty the field for the next one.
      await queryClient.invalidateQueries({
        queryKey: boardKeys.lists(boardId),
      })
      reset()
    },
  })

  // Every new list pushes this form to the right, maybe out of view. Bring it back.
  useEffect(() => {
    formRef.current?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }, [listCount])

  return (
    <form
      ref={formRef}
      noValidate
      aria-label="Add list"
      onSubmit={(event) => {
        // Enter also submits while the last list is still being saved. Without this check it
        // would be added twice.
        if (createMutation.isPending) {
          event.preventDefault()
          return
        }
        void handleSubmit((values) => createMutation.mutate(values))(event)
      }}
      onKeyDown={(event) => {
        if (event.key === 'Escape') onClose()
      }}
      // scroll-mr-6: when scrolled into view, stop with some space on its right.
      className="scroll-mr-6 space-y-3 rounded-xl border bg-muted p-3"
    >
      {createMutation.isError && (
        <Alert variant="destructive">
          <AlertDescription>
            {authErrorMessage(createMutation.error)}
          </AlertDescription>
        </Alert>
      )}
      <FormField
        id="new-list-title"
        label="List title"
        autoComplete="off"
        autoFocus
        error={errors.title?.message}
        {...register('title')}
      />
      <div className="flex gap-2">
        <Button type="submit" size="sm" disabled={createMutation.isPending}>
          {createMutation.isPending ? 'Adding...' : 'Add'}
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onClose}>
          Close
        </Button>
      </div>
    </form>
  )
}
