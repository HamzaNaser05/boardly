// A search box with a magnifying glass. The label is for screen readers and is also the hint
// inside the empty box.
import { SearchIcon } from 'lucide-react'

import { Input } from '@/components/ui/input'

export function SearchField({
  label,
  value,
  onChange,
  maxLength,
}: {
  label: string
  value: string
  onChange: (value: string) => void
  maxLength?: number
}) {
  return (
    <div className="relative w-full sm:w-80">
      <SearchIcon
        aria-hidden
        className="pointer-events-none absolute top-3 left-3 size-4 text-muted-foreground"
      />
      <Input
        type="search"
        aria-label={label}
        placeholder={label}
        autoComplete="off"
        className="pl-9"
        value={value}
        maxLength={maxLength}
        onChange={(event) => onChange(event.target.value)}
      />
    </div>
  )
}
