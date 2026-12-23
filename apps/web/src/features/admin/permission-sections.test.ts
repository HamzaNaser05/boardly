import { expect, it } from 'vitest'

import type { Permission } from './admin-api'
import { toSections } from './permission-sections'

const make = (key: Permission['key']): Permission => ({ key, description: key })

it('puts the permissions under their titles, in the order of the API', () => {
  const sections = toSections(
    (
      [
        'board.view',
        'member.manage',
        'list.create',
        'card.create',
        'card.delete',
        'comment.create',
        'user.view',
        'group.view',
        'activity.read',
      ] as const
    ).map(make),
  )

  expect(
    sections.map(({ title, permissions }) => [
      title,
      permissions.map(({ key }) => key),
    ]),
  ).toEqual([
    ['Boards', ['board.view']],
    ['Board members', ['member.manage']],
    ['Lists', ['list.create']],
    ['Cards', ['card.create', 'card.delete']],
    ['Comments', ['comment.create']],
    ['Administration', ['user.view', 'group.view', 'activity.read']],
  ])
})

it('has no empty sections', () => {
  expect(toSections([])).toEqual([])
})
