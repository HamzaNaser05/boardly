import { Toaster as Sonner, type ToasterProps } from 'sonner'
import {
  CircleCheckIcon,
  InfoIcon,
  TriangleAlertIcon,
  OctagonXIcon,
  Loader2Icon,
} from 'lucide-react'

// The generated file asked the "next-themes" package for the theme. We do not use it: the
// theme comes from the user's settings, so the caller passes it in with the `theme` prop
// (see AppToaster in src/features/settings/).
const Toaster = ({ ...props }: ToasterProps) => {
  return (
    <Sonner
      className="toaster group"
      icons={{
        success: <CircleCheckIcon className="size-4" />,
        info: <InfoIcon className="size-4" />,
        warning: <TriangleAlertIcon className="size-4" />,
        error: <OctagonXIcon className="size-4" />,
        loading: <Loader2Icon className="size-4 animate-spin" />,
      }}
      style={
        {
          '--normal-bg': 'var(--popover)',
          '--normal-text': 'var(--popover-foreground)',
          '--normal-border': 'var(--border)',
          '--border-radius': 'var(--radius)',
          // An open dialog turns off the mouse for the rest of the page. This turns it on
          // again here, so a toast can be closed while a dialog is open.
          pointerEvents: 'auto',
        } as React.CSSProperties
      }
      {...props}
    />
  )
}

export { Toaster }
