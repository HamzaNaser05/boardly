// The Preferences card: theme, time zone, date format and dashboard sort (FR-SET-02).
// The choices are only saved when the user presses "Save" (FR-SET-04: after saving, they
// apply at once, without logging in again).
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { Alert, AlertDescription } from '@/components/ui/alert'
import { LoadingPlaceholder } from '@/components/LoadingPlaceholder'
import { OptionSelect } from '@/components/OptionSelect'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { authErrorMessage } from '@/features/auth/auth-errors'
import { notifyError, notifySuccess } from '@/lib/notify'

import { updateSettings } from './settings-api'
import {
  DASHBOARD_SORT_OPTIONS,
  DATE_FORMAT_OPTIONS,
  getTimeZones,
  THEME_OPTIONS,
  type Settings,
  type SettingsChanges,
} from './settings-options'
import { SETTINGS_KEY, useSettings } from './useSettings'

const SETTING_KEYS = [
  'theme',
  'time_zone',
  'date_format',
  'dashboard_sort',
] as const

// The keys whose value in the form differs from the saved value.
function findChanges(saved: Settings, draft: Settings): SettingsChanges {
  const changes: SettingsChanges = {}
  for (const key of SETTING_KEYS) {
    if (draft[key] !== saved[key]) Object.assign(changes, { [key]: draft[key] })
  }
  return changes
}

export function PreferencesCard() {
  const { data: settings, error, isPending } = useSettings()

  return (
    <Card>
      <CardHeader>
        <CardTitle>Preferences</CardTitle>
        <CardDescription>How Boardly looks and shows dates.</CardDescription>
      </CardHeader>
      <CardContent>
        {isPending && <PreferencesSkeleton />}
        {error && (
          <Alert variant="destructive">
            <AlertDescription>{authErrorMessage(error)}</AlertDescription>
          </Alert>
        )}
        {/* The form starts from the saved values, so it is shown once they are loaded. */}
        {settings && <PreferencesForm saved={settings} />}
      </CardContent>
    </Card>
  )
}

// The same shape as the form below (four labels with dropdowns and the Save button), so the
// card does not change size when the settings arrive.
function PreferencesSkeleton() {
  return (
    <LoadingPlaceholder>
      {SETTING_KEYS.map((key) => (
        <div key={key} className="space-y-2">
          <Skeleton className="h-3.5 w-20" />
          <Skeleton className="h-10 w-full sm:w-80" />
        </div>
      ))}
      <Skeleton className="h-10 w-16" />
    </LoadingPlaceholder>
  )
}

function PreferencesForm({ saved }: { saved: Settings }) {
  const queryClient = useQueryClient()
  // What the dropdowns show now. It differs from `saved` until the user presses Save.
  const [draft, setDraft] = useState<Settings>(saved)
  const changes = findChanges(saved, draft)
  const hasChanges = Object.keys(changes).length > 0

  const saveMutation = useMutation({
    mutationFn: updateSettings,
    // The answer holds all the settings. Putting them in the cache is what makes the new
    // theme apply at once (ThemeSync reads the same cache).
    onSuccess: (newSettings) => {
      queryClient.setQueryData(SETTINGS_KEY, newSettings)
      notifySuccess('Settings saved.')
    },
    onError: (saveError) => notifyError(authErrorMessage(saveError)),
  })

  // The dropdowns give plain text. The values come from our own lists, so they are
  // always valid settings.
  function change<K extends keyof Settings>(key: K, value: string) {
    setDraft({ ...draft, [key]: value as Settings[K] })
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        saveMutation.mutate(changes)
      }}
      className="space-y-4"
    >
      <OptionSelect
        id="theme"
        label="Theme"
        value={draft.theme}
        options={Object.entries(THEME_OPTIONS)}
        onChange={(value) => change('theme', value)}
      />
      <OptionSelect
        id="time-zone"
        label="Time zone"
        value={draft.time_zone}
        options={getTimeZones(saved.time_zone).map((name) => [name, name])}
        onChange={(value) => change('time_zone', value)}
      />
      <OptionSelect
        id="date-format"
        label="Date format"
        value={draft.date_format}
        options={Object.entries(DATE_FORMAT_OPTIONS)}
        onChange={(value) => change('date_format', value)}
      />
      <OptionSelect
        id="dashboard-sort"
        label="Sort my boards by"
        value={draft.dashboard_sort}
        options={Object.entries(DASHBOARD_SORT_OPTIONS)}
        onChange={(value) => change('dashboard_sort', value)}
      />

      <Button type="submit" disabled={!hasChanges || saveMutation.isPending}>
        {saveMutation.isPending ? 'Saving...' : 'Save'}
      </Button>
    </form>
  )
}
