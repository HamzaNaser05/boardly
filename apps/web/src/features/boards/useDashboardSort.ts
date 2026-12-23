// The order of the boards on the dashboard. It is the same setting as "Sort my boards by" on the
// Settings page (FR-SET-02), so a change here shows there too, and on the user's other devices.
import { useMutation, useQueryClient } from '@tanstack/react-query'

import { authErrorMessage } from '@/features/auth/auth-errors'
import { updateSettings } from '@/features/settings/settings-api'
import type { Settings } from '@/features/settings/settings-options'
import { SETTINGS_KEY, useSettings } from '@/features/settings/useSettings'
import { notifyError, notifySuccess } from '@/lib/notify'

export type DashboardSort = Settings['dashboard_sort']

// The API's default, used when the settings could not be loaded.
const DEFAULT_SORT: DashboardSort = 'last_activity'

export function useDashboardSort() {
  const queryClient = useQueryClient()
  const settings = useSettings()

  const sortMutation = useMutation({
    // Two quick changes are saved one after the other, so the last one wins.
    scope: { id: 'dashboard-sort' },
    mutationFn: (sort: DashboardSort) =>
      updateSettings({ dashboard_sort: sort }),
    onSuccess: (newSettings) => {
      queryClient.setQueryData(SETTINGS_KEY, newSettings)
      notifySuccess('Sort order saved.')
    },
    onError: (error) => notifyError(authErrorMessage(error)),
  })

  const savedSort = settings.data?.dashboard_sort ?? DEFAULT_SORT
  return {
    // While it is being saved, show the new order. If the API refuses, the old one is back.
    sort: sortMutation.isPending ? sortMutation.variables : savedSort,
    changeSort: sortMutation.mutate,
    isLoading: settings.isPending,
  }
}
