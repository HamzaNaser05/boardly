// A button that opens a small form with one title field in the same place. "Add list" and
// "Add card" both use it. The form stays open after saving, so several can be added in a row.
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation } from '@tanstack/react-query'
import { PlusIcon } from 'lucide-react'
import {
  useEffect,
  useId,
  useState,
  type ComponentProps,
  type RefObject,
} from 'react'
import { useForm } from 'react-hook-form'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { FormField } from '@/features/auth/FormField'
import { cn } from '@/lib/utils'

import { titleSchema, type TitleValues } from './title-schema'

type AddFormProps = {
  // The words on the button, for example "Add list".
  label: string
  fieldLabel: string
  // Saves the title. It finishes when the new item is on the page.
  onAdd: (title: string) => Promise<void>
  // How many items there are now, and what to scroll to when that number changes.
  itemCount: number
  scrollToRef: RefObject<HTMLElement | null>
  buttonVariant: ComponentProps<typeof Button>['variant']
  buttonClassName?: string
  formClassName: string
}

export function AddForm(props: AddFormProps) {
  const [isOpen, setIsOpen] = useState(false)
  // True only after the form was closed, so the focus goes back to the button then, and not
  // when the page opens.
  const [wasClosed, setWasClosed] = useState(false)

  if (!isOpen) {
    return (
      <Button
        variant={props.buttonVariant}
        className={cn(
          'w-full cursor-pointer justify-start',
          props.buttonClassName,
        )}
        autoFocus={wasClosed}
        onClick={() => setIsOpen(true)}
      >
        <PlusIcon aria-hidden />
        {props.label}
      </Button>
    )
  }
  return (
    <OpenForm
      {...props}
      onClose={() => {
        setIsOpen(false)
        setWasClosed(true)
      }}
    />
  )
}

function OpenForm({
  label,
  fieldLabel,
  onAdd,
  itemCount,
  scrollToRef,
  formClassName,
  onClose,
}: AddFormProps & { onClose: () => void }) {
  // Several of these forms can be open at once, so each field needs its own ID.
  const fieldId = useId()

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<TitleValues>({
    resolver: zodResolver(titleSchema),
    defaultValues: { title: '' },
  })

  const addMutation = useMutation({
    mutationFn: (values: TitleValues) => onAdd(values.title),
    // Empty the field for the next one.
    onSuccess: () => reset(),
  })

  // A new item can end up out of view, or push this form out of view.
  useEffect(() => {
    scrollToRef.current?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }, [itemCount, scrollToRef])

  return (
    <form
      noValidate
      aria-label={label}
      onSubmit={(event) => {
        // Enter also submits while the last one is still being saved. Without this check it
        // would be added twice.
        if (addMutation.isPending) {
          event.preventDefault()
          return
        }
        void handleSubmit((values) => addMutation.mutate(values))(event)
      }}
      onKeyDown={(event) => {
        if (event.key === 'Escape') onClose()
      }}
      className={`space-y-3 ${formClassName}`}
    >
      {addMutation.isError && (
        <Alert variant="destructive">
          <AlertDescription>
            {authErrorMessage(addMutation.error)}
          </AlertDescription>
        </Alert>
      )}
      <FormField
        id={fieldId}
        label={fieldLabel}
        autoComplete="off"
        autoFocus
        error={errors.title?.message}
        {...register('title')}
      />
      <div className="flex gap-2">
        <Button type="submit" size="sm" disabled={addMutation.isPending}>
          {addMutation.isPending ? 'Adding...' : 'Add'}
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onClose}>
          Close
        </Button>
      </div>
    </form>
  )
}
