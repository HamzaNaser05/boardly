// What each event of the activity log is called in the filter, and the sentence it shows:
// "moved the card "Write the report" from "To do" to "Done"". The name of the user who did it
// is written before it. The payload of each event is in docs/requirements.md.
import { CircleUserIcon, KeyRoundIcon } from 'lucide-react'

import { ROLE_LABELS, type BoardRole } from '@/lib/role-labels'

import type { Activity, ActivityEvent } from './admin-api'
import { BOARD_SECTIONS, type SectionInfo } from './permission-sections'

// The names behind the IDs, from the API. A missing ID was deleted.
export type Names = Record<string, string>

// These two are never saved in the log.
type SavedEvent = Exclude<ActivityEvent, 'presence.joined' | 'presence.left'>

type EventInfo = {
  label: string
  describe: (activity: Activity, names: Names) => string
}

// One sentence part for each field that can change.
const FIELD_LABELS: Record<string, string> = {
  title: 'title',
  description: 'description',
  due_date: 'due date',
  name: 'name',
  added_permissions: 'permissions',
  removed_permissions: 'permissions',
}

// Typed as Record: a new event in the API is a TypeScript error here until it has a sentence.
const EVENTS: Record<SavedEvent, EventInfo> = {
  'board.updated': {
    label: 'Board edited',
    describe: (activity) =>
      `changed the ${changedFields(activity)} of the board`,
  },
  'board.deleted': {
    label: 'Board deleted',
    describe: () => 'deleted the board',
  },
  'list.created': {
    label: 'List added',
    describe: ({ payload }) => `added the list ${quote(inside(payload.list))}`,
  },
  'list.updated': {
    label: 'List renamed',
    describe: ({ payload }) => `renamed a list to ${quote(payload.title)}`,
  },
  'list.moved': {
    label: 'List moved',
    describe: ({ payload }, names) =>
      `moved ${thing('list', payload.list_id, names)}`,
  },
  'list.deleted': {
    label: 'List deleted',
    describe: ({ payload }) => `deleted the list ${quote(payload.title)}`,
  },
  'card.created': {
    label: 'Card added',
    describe: ({ payload }) => `added the card ${quote(inside(payload.card))}`,
  },
  'card.updated': {
    label: 'Card edited',
    describe: (activity, names) => {
      const { card_id, assigned_user_id, unassigned_user_id } = activity.payload
      const card = thing('card', card_id, names)
      if (assigned_user_id)
        return `assigned ${person(assigned_user_id, names)} to ${card}`
      if (unassigned_user_id)
        return `unassigned ${person(unassigned_user_id, names)} from ${card}`
      return `changed the ${changedFields(activity)} of ${card}`
    },
  },
  'card.moved': {
    label: 'Card moved',
    describe: ({ payload }, names) => {
      const card = thing('card', payload.card_id, names)
      const from = thing('list', payload.from_list_id, names)
      // Only up or down in the same list.
      if (payload.from_list_id === payload.to_list_id)
        return `moved ${card} inside ${from}`
      return `moved ${card} from ${from} to ${thing('list', payload.to_list_id, names)}`
    },
  },
  'card.deleted': {
    label: 'Card deleted',
    describe: ({ payload }) => `deleted the card ${quote(payload.title)}`,
  },
  'comment.created': {
    label: 'Comment added',
    describe: ({ payload }, names) =>
      `commented on ${thing('card', payload.card_id, names)}`,
  },
  'comment.updated': {
    label: 'Comment edited',
    describe: ({ payload }, names) =>
      `edited a comment on ${thing('card', payload.card_id, names)}`,
  },
  'comment.deleted': {
    label: 'Comment deleted',
    describe: ({ payload }, names) =>
      `deleted a comment on ${thing('card', payload.card_id, names)}`,
  },
  'member.added': {
    label: 'Member joined',
    describe: ({ payload }) => `joined the board as ${role(payload.role)}`,
  },
  'member.role_changed': {
    label: 'Role changed',
    describe: ({ payload }, names) =>
      `changed the role of ${person(payload.user_id, names)} to ${role(payload.role)}`,
  },
  'member.removed': {
    label: 'Member removed or left',
    describe: ({ payload, actor_id }, names) =>
      payload.user_id === actor_id
        ? 'left the board'
        : `removed ${person(payload.user_id, names)} from the board`,
  },
  'group.created': {
    label: 'Group created',
    describe: ({ payload }) => `created the group ${quote(payload.name)}`,
  },
  'group.updated': {
    label: 'Group edited',
    describe: (activity, names) =>
      `changed the ${changedFields(activity)} of ${thing('group', activity.payload.group_id, names)}`,
  },
  'group.deleted': {
    label: 'Group deleted',
    describe: ({ payload }) => `deleted the group ${quote(payload.name)}`,
  },
  'group.assigned': {
    label: 'Group given',
    describe: ({ payload }, names) =>
      `gave ${person(payload.user_id, names)} ${thing('group', payload.group_id, names)}`,
  },
  'group.unassigned': {
    label: 'Group taken away',
    describe: ({ payload }, names) =>
      `took ${thing('group', payload.group_id, names)} away from ${person(payload.user_id, names)}`,
  },
  'user.updated': {
    label: 'Name changed by an admin',
    describe: ({ payload }, names) =>
      `changed the display name of ${person(payload.user_id, names)}`,
  },
  'user.deactivated': {
    label: 'Account deactivated',
    describe: ({ payload }, names) =>
      `deactivated the account of ${person(payload.user_id, names)}`,
  },
  'user.activated': {
    label: 'Account activated',
    describe: ({ payload }, names) =>
      `activated the account of ${person(payload.user_id, names)}`,
  },
  'user.deleted': {
    label: 'Account deleted',
    // The log keeps no name of a deleted account.
    describe: () => 'deleted an account',
  },
}

// The titles and icons in the filter, by the first part of the event.
const SECTIONS: Record<string, SectionInfo> = {
  ...BOARD_SECTIONS,
  group: { title: 'Groups', Icon: KeyRoundIcon },
  user: { title: 'Accounts', Icon: CircleUserIcon },
}

const SAVED_EVENTS = Object.keys(EVENTS) as SavedEvent[]

// The choices of the filter, under their titles.
export const EVENT_SECTIONS = Object.entries(SECTIONS).map(
  ([prefix, { title, Icon }]) => ({
    title,
    Icon,
    events: SAVED_EVENTS.filter((event) => event.startsWith(`${prefix}.`)).map(
      (event) => ({ event, label: EVENTS[event].label }),
    ),
  }),
)

// The address of the page can have anything in it.
export function isSavedEvent(text: string | null): text is SavedEvent {
  return text !== null && Object.hasOwn(EVENTS, text)
}

export function describeActivity(activity: Activity, names: Names): string {
  // Never happens with this version of the API. A newer one may know more events.
  if (!isSavedEvent(activity.event)) return activity.event
  return EVENTS[activity.event].describe(activity, names)
}

// --- Parts of the sentences. The payload comes from JSON, so its values are `unknown`. ---

const quote = (title: unknown) => `"${String(title)}"`

// The title of a new list or card, which is saved whole.
const inside = (item: unknown) => (item as { title: string }).title

const role = (key: unknown) => ROLE_LABELS[key as BoardRole]

const person = (id: unknown, names: Names) =>
  names[String(id)] ?? 'a deleted user'

function thing(kind: 'list' | 'card' | 'group', id: unknown, names: Names) {
  const name = names[String(id)]
  return name === undefined ? `a deleted ${kind}` : `the ${kind} ${quote(name)}`
}

// "title", "title and due date" or "title, description and due date".
function changedFields({ payload }: Activity) {
  const keys = Object.keys(payload.changes as object)
  // A Set, because added and removed permissions are both "permissions".
  const labels = [...new Set(keys.map((key) => FIELD_LABELS[key] ?? key))]
  return new Intl.ListFormat('en-GB').format(labels)
}
