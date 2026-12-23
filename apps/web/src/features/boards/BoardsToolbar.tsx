// The row above the boards: search, and the order they are in.
import { SearchIcon } from 'lucide-react'

import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { DASHBOARD_SORT_OPTIONS } from '@/features/settings/settings-options'

import type { DashboardSort } from './useDashboardSort'

export function BoardsToolbar({
  search,
  onSearch,
  sort,
  onSort,
}: {
  search: string
  onSearch: (search: string) => void
  sort: DashboardSort
  onSort: (sort: DashboardSort) => void
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div className="relative w-full sm:w-80">
        <SearchIcon
          aria-hidden
          className="pointer-events-none absolute top-3 left-3 size-4 text-muted-foreground"
        />
        <Input
          type="search"
          aria-label="Search your boards"
          placeholder="Search your boards"
          autoComplete="off"
          className="pl-9"
          value={search}
          onChange={(event) => onSearch(event.target.value)}
        />
      </div>
      <div className="flex items-center gap-2">
        <Label htmlFor="dashboard-sort">Sort by</Label>
        <Select
          value={sort}
          onValueChange={(value) => onSort(value as DashboardSort)}
        >
          <SelectTrigger id="dashboard-sort" className="w-40">
            <SelectValue />
          </SelectTrigger>
          <SelectContent position="popper">
            {Object.entries(DASHBOARD_SORT_OPTIONS).map(([value, label]) => (
              <SelectItem key={value} value={value}>
                {label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
    </div>
  )
}
