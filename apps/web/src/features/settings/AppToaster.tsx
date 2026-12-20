// The place where toasts (src/lib/notify.ts) appear. It follows the app's theme, so a toast is
// dark when the app is dark.
import { Toaster } from '@/components/ui/sonner'

import { useAppTheme } from './useAppTheme'

export function AppToaster() {
  return <Toaster theme={useAppTheme()} />
}
