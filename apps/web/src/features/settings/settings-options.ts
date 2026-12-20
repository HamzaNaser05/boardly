// The choices for each setting, with the words shown to the user.
import type { components } from '@/lib/api-types'

// The types come from the API's own schema (src/lib/api-types.ts, generated).
export type Settings = components['schemas']['UserSettings']
// Saving sends only the keys that changed, so every key is optional here. (The generated
// type for the request lists all keys, because the API fills in a default for a missing one.)
export type SettingsChanges = Partial<Settings>

// Typed as Record<..., string>: if the API gets a new value, TypeScript shows an error
// here until the new value has a label.
export const THEME_OPTIONS: Record<Settings['theme'], string> = {
  light: 'Light',
  dark: 'Dark',
  system: 'Same as my device',
}

export const DATE_FORMAT_OPTIONS: Record<Settings['date_format'], string> = {
  'DD/MM/YYYY': 'DD/MM/YYYY (31/12/2026)',
  'MM/DD/YYYY': 'MM/DD/YYYY (12/31/2026)',
  'YYYY-MM-DD': 'YYYY-MM-DD (2026-12-31)',
}

export const DASHBOARD_SORT_OPTIONS: Record<
  Settings['dashboard_sort'],
  string
> = {
  last_activity: 'Last activity',
  name: 'Name',
  created: 'Date created',
}

// The API's default and the name the time zone list may not contain.
const UTC = 'UTC'

// The time zone names the browser knows (e.g. "Asia/Amman"), A to Z, always with "UTC".
// The API checks every name again, so a name it does not know is refused, not saved.
// `current` is the saved value: it stays in the list even if this browser does not know it.
export function getTimeZones(current: string): string[] {
  const names = new Set<string>(Intl.supportedValuesOf('timeZone'))
  names.add(UTC)
  names.add(current)
  return [...names].sort()
}
