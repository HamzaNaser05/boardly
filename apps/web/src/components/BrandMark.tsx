// The "B" square that is Boardly's logo. The log-in page and the header both use it.
// By default it is blue with a white "B". The log-in page puts it on a blue panel, so it
// passes other colors through className.
import { cn } from '@/lib/utils'

export function BrandMark({ className }: { className?: string }) {
  return (
    <span
      // The word "Boardly" is always next to it, so screen readers skip the mark.
      aria-hidden="true"
      className={cn(
        'flex size-9 items-center justify-center rounded-lg bg-primary text-xl font-bold text-primary-foreground',
        className,
      )}
    >
      B
    </span>
  )
}
