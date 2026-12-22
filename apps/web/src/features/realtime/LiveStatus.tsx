// Shows in the board's header if the board is connected to the live updates.
import type { LiveState } from './useLiveBoard'

export function LiveStatus({ state }: { state: LiveState }) {
  return (
    // Always there, also while empty: a screen reader only reads out changes inside it.
    <div
      role="status"
      aria-label="Live updates"
      className="text-sm font-medium"
    >
      {state === 'live' && (
        // The word is there because color alone is not enough (docs/ui-kit.md).
        <span
          title="Changes made by others appear by themselves"
          className="flex items-center gap-1.5"
        >
          <span aria-hidden className="size-2 rounded-full bg-success" />
          Live
        </span>
      )}
      {state === 'reconnecting' && (
        // Here and not above the lists: they would jump, also under a card being dragged.
        <span className="block rounded-full bg-warning px-3 py-1 text-warning-foreground">
          Connection lost. Reconnecting...
        </span>
      )}
    </div>
  )
}
