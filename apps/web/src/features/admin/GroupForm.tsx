// What is inside the "Create group" and "Edit group" windows: a name and the permissions
// (FR-ADM-03). Saved together with one button, because it changes everybody who has the group.
import { zodResolver } from '@hookform/resolvers/zod'
import { useRef } from 'react'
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
  const topRef = useRef<HTMLDivElement>(null)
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

  // The errors are under the name, and the button is at the end of a long list. So the window
  // scrolls up, or the user would not see why nothing was saved.
  const showErrors = () => topRef.current?.scrollIntoView({ block: 'center' })

  const choose = (key: PermissionKey, isChosen: boolean) =>
    chosen.onChange(
      isChosen
        ? [...chosen.value, key]
        : chosen.value.filter((other) => other !== key),
    )

  // Ticks or unticks a whole section. The other sections stay as they are.
  const chooseAll = (keys: PermissionKey[], isChosen: boolean) => {
    const others = chosen.value.filter((key) => !keys.includes(key))
    chosen.onChange(isChosen ? [...others, ...keys] : others)
  }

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
          void handleSubmit(
            (values) => saveMutation.mutate(values, { onError: showErrors }),
            showErrors,
          )(event)
        }}
        // Fills the window, so the buttons are at the bottom.
        className="flex grow flex-col gap-6"
      >
        <div ref={topRef} className="space-y-2">
          <FormField
            id="group-name"
            label="Name"
            autoComplete="off"
            error={errors.name?.message}
            {...register('name')}
          />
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
        </div>
        <div className="grid gap-x-8 gap-y-6 sm:grid-cols-2">
          {toSections(permissions).map(
            ({ title, Icon, permissions: inSection }) => {
              // Not the title: an id with a space ("Board members") does not work.
              const titleId = `section-of-${inSection[0].key}`
              const unlocked = inSection
                .map(({ key }) => key)
                .filter((key) => !isLocked(key))
              const hasAll = unlocked.every((key) => chosen.value.includes(key))
              return (
                <div
                  key={title}
                  role="group"
                  aria-labelledby={titleId}
                  className="space-y-3"
                >
                  <div className="flex min-h-8 items-center justify-between gap-2">
                    <h3
                      id={titleId}
                      className="flex items-center gap-2 text-base font-bold"
                    >
                      <Icon aria-hidden className="size-5" />
                      {title}
                    </h3>
                    {unlocked.length > 0 && (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        // Which section, for screen readers.
                        aria-describedby={titleId}
                        onClick={() => chooseAll(unlocked, !hasAll)}
                      >
                        {hasAll ? 'Clear' : 'Select all'}
                      </Button>
                    )}
                  </div>
                  {inSection.map(({ key, description }) => {
                    const locked = isLocked(key)
                    const id = `permission-${key}`
                    return (
                      <div key={key} className="flex items-start gap-3">
                        <Checkbox
                          // Moving with the Tab key: scrolls far enough to be above the buttons.
                          className="scroll-mb-24"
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
                </div>
              )
            },
          )}
        </div>
        {/* The list is long, so the buttons stay at the bottom of the window while it scrolls
            behind them. The negative margins cover the space (p-6) around the window's content. */}
        <DialogFooter className="sticky -bottom-6 -mx-6 -mb-6 flex-row justify-end border-t bg-popover px-6 py-4">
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
