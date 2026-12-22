// A label and a dropdown, put together the same way every time.
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { cn } from '@/lib/utils'

export function OptionSelect({
  id,
  label,
  value,
  options,
  onChange,
  className,
  autoFocus,
}: {
  id: string
  label: string
  value: string
  // The choices as [value, words shown to the user] pairs.
  options: [string, string][]
  onChange: (value: string) => void
  // Extra classes for the dropdown button, for example another width.
  className?: string
  // Puts the keyboard focus here when the dropdown appears.
  autoFocus?: boolean
}) {
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>{label}</Label>
      <Select value={value} onValueChange={onChange}>
        <SelectTrigger
          id={id}
          autoFocus={autoFocus}
          className={cn('w-full sm:w-80', className)}
        >
          <SelectValue />
        </SelectTrigger>
        {/* As wide as the field: a long choice goes on the next line. */}
        <SelectContent
          position="popper"
          className="max-w-(--radix-select-trigger-width)"
        >
          {options.map(([optionValue, optionLabel]) => (
            <SelectItem key={optionValue} value={optionValue}>
              {optionLabel}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  )
}
