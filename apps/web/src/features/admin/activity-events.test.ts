import { describe, expect, it } from 'vitest'

import {
  describeActivity,
  EVENT_SECTIONS,
  isSavedEvent,
} from './activity-events'
import type { ActivityEvent } from './admin-api'

const NAMES = {
  sara: 'Sara',
  card: 'Write the report',
  todo: 'To do',
  done: 'Done',
  support: 'Support',
}

function sentence(
  event: ActivityEvent,
  payload: Record<string, unknown> = {},
  names: Record<string, string> = NAMES,
) {
  const activity = {
    id: 'activity',
    event,
    board_id: 'board',
    actor_id: 'root',
    payload,
    created_at: '2026-12-23T11:05:00Z',
  }
  return describeActivity(activity, names)
}

describe('describeActivity', () => {
  // The payloads are the ones that the API saves (apps/api/tests/test_activity_log.py).
  it.each<[ActivityEvent, Record<string, unknown>, string]>([
    [
      'board.updated',
      { changes: { title: 'New', description: null } },
      'changed the title and description of the board',
    ],
    ['board.deleted', { title: 'Roadmap' }, 'deleted the board'],
    [
      'list.created',
      { list: { id: 'l', title: 'Later' } },
      'added the list "Later"',
    ],
    [
      'list.updated',
      { list_id: 'todo', title: 'Never' },
      'renamed a list to "Never"',
    ],
    [
      'list.moved',
      { list_id: 'todo', after_list_id: null },
      'moved the list "To do"',
    ],
    [
      'list.deleted',
      { list_id: 'gone', title: 'Never' },
      'deleted the list "Never"',
    ],
    [
      'card.created',
      { card: { id: 'c', title: 'New' } },
      'added the card "New"',
    ],
    [
      'card.updated',
      { card_id: 'card', version: 2, changes: { due_date: '2027-01-15' } },
      'changed the due date of the card "Write the report"',
    ],
    [
      'card.updated',
      { card_id: 'card', assigned_user_id: 'sara' },
      'assigned Sara to the card "Write the report"',
    ],
    [
      'card.updated',
      { card_id: 'card', unassigned_user_id: 'sara' },
      'unassigned Sara from the card "Write the report"',
    ],
    [
      'card.moved',
      { card_id: 'card', from_list_id: 'todo', to_list_id: 'done' },
      'moved the card "Write the report" from the list "To do" to the list "Done"',
    ],
    [
      'card.moved',
      { card_id: 'card', from_list_id: 'todo', to_list_id: 'todo' },
      'moved the card "Write the report" inside the list "To do"',
    ],
    [
      'card.deleted',
      { card_id: 'gone', title: 'Old' },
      'deleted the card "Old"',
    ],
    [
      'comment.created',
      { card_id: 'card' },
      'commented on the card "Write the report"',
    ],
    [
      'comment.updated',
      { card_id: 'card' },
      'edited a comment on the card "Write the report"',
    ],
    [
      'comment.deleted',
      { card_id: 'card' },
      'deleted a comment on the card "Write the report"',
    ],
    [
      'member.added',
      { user_id: 'root', role: 'editor' },
      'joined the board as Editor',
    ],
    [
      'member.role_changed',
      { user_id: 'sara', role: 'owner' },
      'changed the role of Sara to Owner',
    ],
    ['member.removed', { user_id: 'sara' }, 'removed Sara from the board'],
    ['member.removed', { user_id: 'root' }, 'left the board'],
    [
      'group.created',
      { group_id: 'support', name: 'Help', permissions: [] },
      'created the group "Help"',
    ],
    [
      'group.updated',
      {
        group_id: 'support',
        changes: {
          name: 'Support',
          added_permissions: ['user.view'],
          removed_permissions: ['group.view'],
        },
      },
      'changed the name and permissions of the group "Support"',
    ],
    [
      'group.deleted',
      { group_id: 'gone', name: 'Help' },
      'deleted the group "Help"',
    ],
    [
      'group.assigned',
      { user_id: 'sara', group_id: 'support' },
      'gave Sara the group "Support"',
    ],
    [
      'group.unassigned',
      { user_id: 'sara', group_id: 'support' },
      'took the group "Support" away from Sara',
    ],
    [
      'user.updated',
      { user_id: 'sara', changed: ['display_name'] },
      'changed the display name of Sara',
    ],
    [
      'user.deactivated',
      { user_id: 'sara' },
      'deactivated the account of Sara',
    ],
    ['user.activated', { user_id: 'sara' }, 'activated the account of Sara'],
    ['user.deleted', { user_id: 'gone' }, 'deleted an account'],
  ])('%s %o', (event, payload, expected) => {
    expect(sentence(event, payload)).toBe(expected)
  })

  it('says when something was deleted later', () => {
    const moved = { card_id: 'card', from_list_id: 'todo', to_list_id: 'done' }
    expect(sentence('card.moved', moved, {})).toBe(
      'moved a deleted card from a deleted list to a deleted list',
    )
    expect(sentence('user.activated', { user_id: 'sara' }, {})).toBe(
      'activated the account of a deleted user',
    )
  })
})

describe('the choices of the filter', () => {
  it('has every event once, under a title', () => {
    const events = EVENT_SECTIONS.flatMap((section) => section.events)
    expect(events).toHaveLength(25)
    expect(new Set(events.map(({ label }) => label)).size).toBe(25)
    expect(EVENT_SECTIONS.find(({ title }) => title === 'Cards')).toMatchObject(
      {
        events: [
          { event: 'card.created', label: 'Card added' },
          { event: 'card.updated', label: 'Card edited' },
          { event: 'card.moved', label: 'Card moved' },
          { event: 'card.deleted', label: 'Card deleted' },
        ],
      },
    )
  })

  it('knows which text is an event', () => {
    expect(isSavedEvent('card.moved')).toBe(true)
    for (const text of [null, '', 'card.exploded', 'toString'])
      expect(isSavedEvent(text)).toBe(false)
  })
})
