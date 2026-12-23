// The filters in the address of the activity page: /admin/activity?board_id=...&event=card.moved
export type FilterName = 'board_id' | 'actor_id' | 'event'

// The same address with one filter changed, or taken away (null). The other filters stay.
export function withFilter(
  params: URLSearchParams,
  name: FilterName,
  value: string | null,
) {
  const changed = new URLSearchParams(params)
  if (value === null) changed.delete(name)
  else changed.set(name, value)
  return changed
}
