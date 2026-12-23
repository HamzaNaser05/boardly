// The dropdown on the Users page that shows only the users with one group (FR-ADM-07).
import { useQuery } from '@tanstack/react-query'

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'

import { adminKeys, getGroups } from './admin-api'

// Radix does not allow an empty text as the value of an item.
const ALL_GROUPS = 'all'

export function GroupFilter({
  groupId,
  onChange,
}: {
  groupId: string | undefined
  // Undefined: every user.
  onChange: (groupId: string | undefined) => void
}) {
  const query = useQuery({
    queryKey: adminKeys.groups,
    queryFn: ({ signal }) => getGroups(signal),
  })
  // The roles on a board are not on this page: everybody has those on their own boards.
  const groups = query.data?.filter((group) => group.scope === 'system') ?? []

  // An empty value shows the placeholder: the groups are not here yet, or this one was deleted.
  const isKnown = groups.some((group) => group.id === groupId)
  const value = groupId === undefined ? ALL_GROUPS : isKnown ? groupId : ''

  return (
    <Select
      value={value}
      onValueChange={(id) => onChange(id === ALL_GROUPS ? undefined : id)}
    >
      <SelectTrigger aria-label="Group" className="w-full sm:w-60">
        <SelectValue
          placeholder={query.isPending ? 'Loading...' : 'Unknown group'}
        />
      </SelectTrigger>
      <SelectContent position="popper">
        <SelectItem value={ALL_GROUPS}>All groups</SelectItem>
        {groups.map((group) => (
          <SelectItem key={group.id} value={group.id}>
            {group.name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}
