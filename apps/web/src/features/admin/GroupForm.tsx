// What is inside the "Create group" and "Edit group" windows: a name and the permissions
// (FR-ADM-03). Saved together with one button, because it changes everybody who has the group.
import { zodResolver } from '@hookform/resolvers/zod'
import { useController, useForm } from 'react-hook-form'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import {
  DialogClose,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { FormField } from '@/features/auth/FormField'
import type { User } from '@/features/auth/useCurrentUser'
import type { PermissionKey } from '@/features/board-view/board-view-api'
import { cn } from '@/lib/utils'

import {
  createGroup,
  updateGroup,
  type Group,
  type Permission,
} from './admin-api'
import { groupSchema, type GroupValues } from './group-schema'
import { toSections } from './permission-sections'
import { useGroupChange } from './useGroupChange'

export function GroupForm({
  group,
  permissions,
  currentUser,
  onSaved,
}: {
  // The group to edit. Without it, the form makes a new one.
  group?: Group
  // Every permission that exists.
  permissions: Permission[]
  currentUser: User
  onSaved: () => void
}) {
  const savedKeys = group?.permissions ?? []

  const {
    register,
    control,
    handleSubmit,
    formState: { errors, isDirty },
  } = useForm<GroupValues>({
    resolver: zodResolver(groupSchema),
    defaultValues: { name: group?.name ?? '', permissions: savedKeys },
  })
  const { field: chosen } = useController({ control, name: 'permissions' })

  const saveMutation = useGroupChange({
    save: ({ name, permissions: keys }: GroupValues) => {
      if (!group) return createGroup({ name, permissions: keys })
      // Without a change of the permissions we do not send them. So renaming a group never
      // undoes what another admin changed in the meantime.
      const isSame =
        keys.length === savedKeys.length &&
        keys.every((key) => savedKeys.includes(key))
      return updateGroup(
        group.id,
        isSame ? { name } : { name, permissions: keys },
      )
    },
    message: () => (group ? 'Group saved.' : 'Group created.'),
    onSaved,
  })

  const choose = (key: PermissionKey, isChosen: boolean) =>
    chosen.onChange(
      isChosen
        ? [...chosen.value, key]
        : chosen.value.filter((other) => other !== key),
    )

  // The API has the same rule: you can only give what you have. What is already in the group can
  // be taken out, because that gives nobody more.
  const isLocked = (key: PermissionKey) =>
    !currentUser.permissions.includes(key) && !savedKeys.includes(key)

  return (
    <>
      <DialogHeader>
        <DialogTitle>{group ? 'Edit group' : 'Create group'}</DialogTitle>
        <DialogDescription>
          The permissions count in the whole app: "Delete cards" means the cards
          of every board.
          {group && ' Changes count at once for everyone who has this group.'}
        </DialogDescription>
      </DialogHeader>
      <form
        noValidate
        onSubmit={(event) => {
          void handleSubmit((values) => saveMutation.mutate(values))(event)
        }}
        // Fills the window, so the buttons are at the bottom.
        className="flex grow flex-col gap-6"
      >
        <FormField
          id="group-name"
          label="Name"
          autoComplete="off"
          error={errors.name?.message}
          {...register('name')}
        />
        <div className="grid gap-x-8 gap-y-6 sm:grid-cols-2">
          {toSections(permissions).map((section) => (
            <fieldset key={section.title} className="space-y-3">
              <legend className="text-base font-bold">{section.title}</legend>
              {section.permissions.map(({ key, description }) => {
                const locked = isLocked(key)
                const id = `permission-${key}`
                return (
                  <div key={key} className="flex items-start gap-3">
                    <Checkbox
                      id={id}
                      checked={chosen.value.includes(key)}
                      onCheckedChange={(checked) =>
                        choose(key, checked === true)
                      }
                      disabled={locked}
                      aria-describedby={locked ? `${id}-reason` : undefined}
                    />
                    <div>
                      <Label
                        htmlFor={id}
                        className={cn(
                          'leading-5 font-normal',
                          !locked && 'cursor-pointer',
                        )}
                      >
                        {description}
                      </Label>
                      {locked && (
                        <p
                          id={`${id}-reason`}
                          className="text-sm text-muted-foreground"
                        >
                          You do not have this permission.
                        </p>
                      )}
                    </div>
                  </div>
                )
              })}
            </fieldset>
          ))}
        </div>
        {/* Next to the buttons: the list is long, so the top can be out of sight. */}
        {errors.permissions && (
          <p role="alert" className="text-sm text-destructive">
            {errors.permissions.message}
          </p>
        )}
        {saveMutation.isError && (
          <Alert variant="destructive">
            <AlertDescription>
              {authErrorMessage(saveMutation.error)}
            </AlertDescription>
          </Alert>
        )}
        <DialogFooter>
          <DialogClose asChild>
            <Button type="button" variant="outline">
              Cancel
            </Button>
          </DialogClose>
          <Button type="submit" disabled={!isDirty || saveMutation.isPending}>
            {saveMutation.isPending ? 'Saving...' : group ? 'Save' : 'Create'}
          </Button>
        </DialogFooter>
      </form>
    </>
  )
}
