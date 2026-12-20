// Puts the app into the user's theme (light, dark or same as the device) as soon as the
// settings are known, and back to "same as the device" when nobody is logged in (FR-SET-02).
// It shows nothing: it only keeps <html class="dark"> right.
import { useTheme } from '@/hooks/useTheme'

import { useAppTheme } from './useAppTheme'

export function ThemeSync() {
  useTheme(useAppTheme())
  return null
}
