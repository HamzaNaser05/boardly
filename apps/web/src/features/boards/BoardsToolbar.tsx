// The row above the boards: search, and the order they are in.
import { SearchField } from '@/components/SearchField'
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
      <SearchField
        label="Search your boards"
        value={search}
        onChange={onSearch}
      />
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
