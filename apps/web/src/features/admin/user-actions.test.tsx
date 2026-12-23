// @vitest-environment jsdom
// The "..." menu of a user: the name, the groups, deactivating and deleting.
import {
  screen,
  waitFor,
  within,
  type BoundFunctions,
  type queries,
} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import type { PermissionKey } from '@/features/board-view/board-view-api'
import { startSession } from '@/lib/session-store'
import { renderWithQuery } from '@/test/render'
import { resetSession } from '@/test/session'
import { server, startFakeApi } from '@/test/server'

import type { AdminUser, Group } from './admin-api'
import { UsersPage } from './UsersPage'

startFakeApi()

const ALL_KEYS: PermissionKey[] = [
  'user.view',
  'user.update',
  'user.delete',
  'group.view',
  'group.assign',
]

const makeGroup = (
  name: string,
  permissions: PermissionKey[],
  changes: Partial<Group> = {},
): Group => ({
  id: `group-${name}`,
  name,
  scope: 'system',
  is_builtin: true,
  permissions,
  ...changes,
})

const GROUPS = [
  makeGroup('Super Admin', ALL_KEYS),
  makeGroup('Auditor', ['user.view', 'group.view']),
  makeGroup('User', []),
  makeGroup('Support', ['user.view'], { is_builtin: false }),
  makeGroup('Owner', [], { scope: 'board' }),
]

function makeUser(name: string, groupNames: string[]): AdminUser {
  return {
    id: `id-${name}`,
    email: `${name}@Example.com`,
    display_name: name,
    is_verified: true,
    is_active: true,
    created_at: '2026-12-20T09:00:00Z',
    groups: GROUPS.filter((group) => groupNames.includes(group.name)).map(
      ({ id, name, is_builtin }) => ({ id, name, is_builtin }),
    ),
  }
}

// What the fake API has saved, the calls it got, and what the logged-in user (Root) may do.
let users: AdminUser[]
let calls: string[]
let myPermissions: PermissionKey[]

const refuse = (status: number, code: string, message: string) =>
  HttpResponse.json(
    { error: { code, message, details: null, request_id: 'r' } },
    { status },
  )

const LAST_ADMIN = 'At least one active Super Admin must stay.'

beforeEach(() => {
  resetSession()
  startSession('token-123')
  users = [
    makeUser('Root', ['Super Admin', 'User']),
    makeUser('Sara', ['User']),
  ]
  calls = []
  myPermissions = ALL_KEYS

  const change = (id: unknown, update: (user: AdminUser) => AdminUser) => {
    users = users.map((user) => (user.id === id ? update(user) : user))
    return HttpResponse.json(users.find((user) => user.id === id))
  }
  server.use(
    http.get('/api/v1/users/me', () =>
      HttpResponse.json({ ...users[0], permissions: myPermissions }),
    ),
    http.get('/api/v1/admin/users', () =>
      HttpResponse.json({ users, has_more: false }),
    ),
    http.get('/api/v1/admin/groups', () => HttpResponse.json(GROUPS)),
    http.patch('/api/v1/admin/users/:id', async ({ params, request }) => {
      const body = (await request.json()) as { display_name: string }
      calls.push(`rename ${String(params.id)} ${JSON.stringify(body)}`)
      return change(params.id, (user) => ({ ...user, ...body }))
    }),
    http.post('/api/v1/admin/users/:id/:action', ({ params }) => {
      calls.push(`${String(params.action)} ${String(params.id)}`)
      return change(params.id, (user) => ({
        ...user,
        is_active: params.action === 'activate',
      }))
    }),
    http.delete('/api/v1/admin/users/:id', ({ params }) => {
      calls.push(`delete ${String(params.id)}`)
      users = users.filter((user) => user.id !== params.id)
      return new HttpResponse(null, { status: 204 })
    }),
    http.put('/api/v1/admin/users/:id/groups/:groupId', ({ params }) => {
      calls.push(`give ${String(params.id)} ${String(params.groupId)}`)
      const group = GROUPS.find(({ id }) => id === params.groupId)!
      change(params.id, (user) => ({
        ...user,
        groups: [...user.groups, group],
      }))
      return new HttpResponse(null, { status: 204 })
    }),
    http.delete('/api/v1/admin/users/:id/groups/:groupId', ({ params }) => {
      calls.push(`take ${String(params.id)} ${String(params.groupId)}`)
      change(params.id, (user) => ({
        ...user,
        groups: user.groups.filter(({ id }) => id !== params.groupId),
      }))
      return new HttpResponse(null, { status: 204 })
    }),
  )
})

const showPage = () =>
  renderWithQuery(
    <MemoryRouter>
      <UsersPage />
    </MemoryRouter>,
  )

async function openMenu(name: string) {
  const user = userEvent.setup()
  showPage()
  await user.click(
    await screen.findByRole('button', { name: `Actions for ${name}` }),
  )
  return user
}

const itemsInMenu = () =>
  screen.getAllByRole('menuitem').map((item) => item.textContent)

// Opens the menu of a user, chooses an action, and gives back its window.
async function openWindow(name: string, action: string) {
  const user = await openMenu(name)
  await user.click(screen.getByRole('menuitem', { name: action }))
  return { user, dialog: within(await screen.findByRole('dialog')) }
}

describe('the menu', () => {
  it('has every action for a Super Admin', async () => {
    await openMenu('Sara')
    expect(itemsInMenu()).toEqual([
      'Edit name',
      'Manage groups',
      'Deactivate',
      'Delete account',
    ])
  })

  it('cannot block or delete yourself', async () => {
    await openMenu('Root')
    expect(itemsInMenu()).toEqual(['Edit name', 'Manage groups'])
  })

  it('is not there for somebody who can only look', async () => {
    myPermissions = ['user.view', 'group.view']
    showPage()
    await screen.findByText('Sara@Example.com')
    await screen.findByText('(you)')
    expect(screen.queryByRole('button', { name: /Actions for/ })).toBeNull()
  })

  it.each<[PermissionKey[], string[]]>([
    [['user.update'], ['Edit name']],
    [['group.assign', 'group.view'], ['Manage groups']],
    [['user.delete'], ['Deactivate', 'Delete account']],
    // The window shows all the groups, so without reading them it cannot work.
    [['user.update', 'group.assign'], ['Edit name']],
  ])('with only %j it has %j', async (permissions, expected) => {
    myPermissions = ['user.view', ...permissions]
    await openMenu('Sara')
    expect(itemsInMenu()).toEqual(expected)
  })
})

describe('the name', () => {
  it('is saved, without the spaces around it', async () => {
    const { user, dialog } = await openWindow('Sara', 'Edit name')
    const field = dialog.getByLabelText('Display name')
    expect(
      dialog.getByRole<HTMLButtonElement>('button', { name: 'Save' }).disabled,
    ).toBe(true)

    await user.clear(field)
    await user.type(field, '  Sara Ali ')
    await user.click(dialog.getByRole('button', { name: 'Save' }))

    expect(await screen.findByText('Name saved.')).toBeTruthy()
    expect(calls).toEqual(['rename id-Sara {"display_name":"Sara Ali"}'])
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(screen.getByText('Sara Ali')).toBeTruthy()
  })

  it('cannot be empty', async () => {
    const { user, dialog } = await openWindow('Sara', 'Edit name')
    await user.clear(dialog.getByLabelText('Display name'))
    await user.click(dialog.getByRole('button', { name: 'Save' }))

    expect(await dialog.findByText('Enter your name.')).toBeTruthy()
    expect(calls).toEqual([])
  })

  it('stays open and says why when the API refuses', async () => {
    const message =
      'You cannot change a user who has more permissions than you.'
    server.use(
      http.patch('/api/v1/admin/users/:id', () =>
        refuse(403, 'forbidden', message),
      ),
    )
    const { user, dialog } = await openWindow('Sara', 'Edit name')
    await user.type(dialog.getByLabelText('Display name'), 'h')
    await user.click(dialog.getByRole('button', { name: 'Save' }))

    expect(await dialog.findByText(message)).toBeTruthy()
  })
})

describe('deactivating', () => {
  it('asks first, and activating again does not', async () => {
    const { user, dialog } = await openWindow('Sara', 'Deactivate')
    expect(calls).toEqual([])

    await user.click(dialog.getByRole('button', { name: 'Deactivate' }))

    expect(await screen.findByText('Sara was deactivated.')).toBeTruthy()
    expect(screen.getByText('Deactivated')).toBeTruthy()
    expect(screen.queryByRole('dialog')).toBeNull()

    await user.click(screen.getByRole('button', { name: 'Actions for Sara' }))
    await user.click(screen.getByRole('menuitem', { name: 'Activate' }))

    expect(await screen.findByText('Sara can log in again.')).toBeTruthy()
    expect(screen.queryByText('Deactivated')).toBeNull()
    expect(calls).toEqual(['deactivate id-Sara', 'activate id-Sara'])
  })

  it('says why activating failed', async () => {
    users = [users[0], { ...users[1], is_active: false }]
    server.use(
      http.post('/api/v1/admin/users/:id/activate', () =>
        refuse(403, 'forbidden', 'Not allowed.'),
      ),
    )
    const user = await openMenu('Sara')
    await user.click(screen.getByRole('menuitem', { name: 'Activate' }))

    expect(await screen.findByText('Not allowed.')).toBeTruthy()
  })
})

describe('deleting', () => {
  it('waits until the email is typed', async () => {
    const { user, dialog } = await openWindow('Sara', 'Delete account')
    const button = dialog.getByRole<HTMLButtonElement>('button', {
      name: 'Delete account',
    })
    const field = dialog.getByLabelText('Type Sara@Example.com to confirm')
    expect(button.disabled).toBe(true)

    await user.type(field, 'sara@example.co')
    expect(button.disabled).toBe(true)

    // Upper and lower case do not matter, and neither does a space from copying.
    await user.type(field, 'm ')
    await user.click(button)

    expect(
      await screen.findByText('The account of Sara was deleted.'),
    ).toBeTruthy()
    expect(calls).toEqual(['delete id-Sara'])
    expect(screen.queryByText('Sara@Example.com')).toBeNull()
  })

  it('says it when another admin was faster, and loads the list again', async () => {
    const { user, dialog } = await openWindow('Sara', 'Deactivate')
    server.use(
      http.post('/api/v1/admin/users/:id/deactivate', () => {
        users = [users[0]]
        return refuse(404, 'not_found', 'User not found.')
      }),
    )
    await user.click(dialog.getByRole('button', { name: 'Deactivate' }))

    await waitFor(() =>
      expect(screen.queryByText('Sara@Example.com')).toBeNull(),
    )
    expect(screen.getByText('User not found.')).toBeTruthy()
  })
})

describe('the groups', () => {
  const box = (dialog: BoundFunctions<typeof queries>, name: string) =>
    dialog.findByRole<HTMLButtonElement>('checkbox', { name })
  const isTicked = (element: HTMLElement) =>
    element.getAttribute('aria-checked') === 'true'

  it('shows the system groups, and saves each click', async () => {
    const { user, dialog } = await openWindow('Sara', 'Manage groups')
    const auditor = await box(dialog, 'Auditor')
    expect(
      dialog.getAllByRole('checkbox').map((element) => isTicked(element)),
    ).toEqual([false, false, true, false])

    await user.click(auditor)
    expect(
      await screen.findByText('Sara now has the group "Auditor".'),
    ).toBeTruthy()
    expect(isTicked(auditor)).toBe(true)

    // Without a question: it is somebody else.
    await user.click(auditor)
    expect(
      await screen.findByText('Sara no longer has the group "Auditor".'),
    ).toBeTruthy()
    expect(isTicked(auditor)).toBe(false)
    expect(calls).toEqual([
      'give id-Sara group-Auditor',
      'take id-Sara group-Auditor',
    ])
  })

  it('locks the User group, and groups with more than you have', async () => {
    myPermissions = ['user.view', 'group.view', 'group.assign']
    const { dialog } = await openWindow('Sara', 'Manage groups')

    expect((await box(dialog, 'User')).disabled).toBe(true)
    expect((await box(dialog, 'Super Admin')).disabled).toBe(true)
    expect((await box(dialog, 'Auditor')).disabled).toBe(false)
    expect((await box(dialog, 'Support')).disabled).toBe(false)
    expect(dialog.getByText('Every account has this group.')).toBeTruthy()
    expect(
      dialog.getAllByText('It has a permission that you do not have.'),
    ).toHaveLength(1)
  })

  it('puts the tick back and says why when the API refuses', async () => {
    server.use(
      http.put('/api/v1/admin/users/:id/groups/:groupId', () =>
        refuse(403, 'forbidden', 'Not allowed.'),
      ),
    )
    const { user, dialog } = await openWindow('Sara', 'Manage groups')
    const auditor = await box(dialog, 'Auditor')
    await user.click(auditor)

    expect(await dialog.findByText('Not allowed.')).toBeTruthy()
    expect(isTicked(auditor)).toBe(false)
  })

  it('asks before you take a group away from yourself', async () => {
    let refused = true
    server.use(
      http.delete('/api/v1/admin/users/:id/groups/:groupId', ({ params }) => {
        if (refused) return refuse(409, 'conflict', LAST_ADMIN)
        calls.push(`take ${String(params.id)} ${String(params.groupId)}`)
        myPermissions = ['user.view']
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const { user, dialog } = await openWindow('Root', 'Manage groups')
    await user.click(await box(dialog, 'Super Admin'))

    const question = within(
      await screen.findByRole('dialog', {
        name: 'Take "Super Admin" away from yourself?',
      }),
    )
    await user.click(question.getByRole('button', { name: 'Take away' }))
    expect(await question.findByText(LAST_ADMIN)).toBeTruthy()

    refused = false
    await user.click(question.getByRole('button', { name: 'Take away' }))

    // What you may do is loaded again, so the menus are gone at once.
    await waitFor(() =>
      expect(screen.queryByRole('button', { name: /Actions for/ })).toBeNull(),
    )
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(calls).toEqual(['take id-Root group-Super Admin'])
  })

  it('can load the groups again after an error', async () => {
    let broken = true
    server.use(
      http.get('/api/v1/admin/groups', () =>
        broken ? HttpResponse.error() : HttpResponse.json(GROUPS),
      ),
    )
    const { user, dialog } = await openWindow('Sara', 'Manage groups')
    const button = await dialog.findByRole('button', { name: 'Try again' })
    broken = false
    await user.click(button)

    expect(await box(dialog, 'Auditor')).toBeTruthy()
  })
})
