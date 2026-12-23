// @vitest-environment jsdom
// The Groups page, and the menu of the admin area.
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { PermissionKey } from '@/features/board-view/board-view-api'
import { startSession } from '@/lib/session-store'
import { renderWithQuery } from '@/test/render'
import { resetSession } from '@/test/session'
import { server, startFakeApi } from '@/test/server'

import type { Group, Permission } from './admin-api'
import { AdminHome, AdminLayout } from './AdminLayout'
import { GroupsPage } from './GroupsPage'
import { RequirePermission } from './RequirePermission'

startFakeApi()

const PERMISSIONS: Permission[] = [
  { key: 'card.delete', description: 'Delete cards' },
  { key: 'user.view', description: 'View the list of users' },
  { key: 'user.update', description: 'Edit any user' },
]
const ALL_KEYS: PermissionKey[] = [
  'card.delete',
  'user.view',
  'user.update',
  'group.view',
  'group.create',
  'group.update',
  'group.delete',
]

const makeGroup = (
  name: string,
  permissions: PermissionKey[],
  changes: Partial<Group> = {},
): Group => ({
  id: `id-${name}`,
  name,
  scope: 'system',
  is_builtin: true,
  permissions,
  ...changes,
})

// What the fake API has saved, the changes it got, and what the logged-in user may do.
let groups: Group[]
let calls: unknown[]
let myPermissions: PermissionKey[]

const refuse = (status: number, code: string, message: string) =>
  HttpResponse.json(
    { error: { code, message, details: null, request_id: 'r' } },
    { status },
  )

beforeEach(() => {
  resetSession()
  startSession('token-123')
  groups = [
    makeGroup('Auditor', ['user.view']),
    makeGroup('Support', ['card.delete', 'user.view'], { is_builtin: false }),
    makeGroup('Editor', ['card.delete'], { scope: 'board' }),
  ]
  calls = []
  myPermissions = ALL_KEYS

  server.use(
    http.get('/api/v1/users/me', () =>
      HttpResponse.json({
        id: 'me',
        email: 'root@example.com',
        display_name: 'Root',
        is_verified: true,
        created_at: '2026-12-20T09:00:00Z',
        permissions: myPermissions,
      }),
    ),
    http.get('/api/v1/admin/permissions', () => HttpResponse.json(PERMISSIONS)),
    http.get('/api/v1/admin/groups', () => HttpResponse.json(groups)),
    http.post('/api/v1/admin/groups', async ({ request }) => {
      const body = (await request.json()) as Partial<Group>
      calls.push(['create', body])
      const group = { ...makeGroup('new', []), is_builtin: false, ...body }
      groups = [...groups, group]
      return HttpResponse.json(group, { status: 201 })
    }),
    http.patch('/api/v1/admin/groups/:id', async ({ params, request }) => {
      const body = (await request.json()) as Partial<Group>
      calls.push(['update', params.id, body])
      groups = groups.map((group) =>
        group.id === params.id ? { ...group, ...body } : group,
      )
      return HttpResponse.json(groups.find(({ id }) => id === params.id))
    }),
    http.delete('/api/v1/admin/groups/:id', ({ params }) => {
      calls.push(['delete', params.id])
      groups = groups.filter(({ id }) => id !== params.id)
      return new HttpResponse(null, { status: 204 })
    }),
  )
})

const showPage = (path = '/admin/groups') =>
  renderWithQuery(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/admin" element={<AdminHome />} />
        <Route element={<AdminLayout />}>
          <Route element={<RequirePermission permission="user.view" />}>
            <Route path="/admin/users" element={<p>Users page</p>} />
          </Route>
          <Route element={<RequirePermission permission="group.view" />}>
            <Route path="/admin/groups" element={<GroupsPage />} />
          </Route>
        </Route>
      </Routes>
    </MemoryRouter>,
  )

describe('the admin menu', () => {
  const linksInMenu = async () =>
    within(await screen.findByRole('navigation', { name: 'Admin pages' }))
      .getAllByRole('link')
      .map((link) => link.textContent)

  it('has the pages that the user may open, and shows which one is open', async () => {
    showPage()
    expect(await linksInMenu()).toEqual(['Users', 'Groups'])
    expect(
      screen.getByRole('link', { name: 'Groups' }).getAttribute('aria-current'),
    ).toBe('page')
  })

  it('opens the first page at /admin', async () => {
    showPage('/admin')
    expect(await screen.findByText('Users page')).toBeTruthy()
  })

  it('opens the groups at /admin for somebody who cannot see the users', async () => {
    myPermissions = ['group.view']
    showPage('/admin')
    expect(await screen.findByRole('heading', { name: 'Groups' })).toBeTruthy()
    expect(await linksInMenu()).toEqual(['Groups'])
  })

  it('is not there for somebody without admin pages', async () => {
    myPermissions = ['card.delete']
    showPage('/admin')
    expect(
      await screen.findByText("You don't have access to this page."),
    ).toBeTruthy()
    expect(screen.queryByRole('navigation')).toBeNull()
  })
})

describe('the list', () => {
  const section = async (title: string) => {
    const element = (
      await screen.findByRole('heading', { name: title })
    ).closest('section')
    return within(element!)
  }

  it('has the groups for the app and for a board apart', async () => {
    showPage()
    const app = await section('For the whole app')
    const board = await section('For one board')

    expect(
      app.getByRole('button', { name: /Auditor.*1 permission.*Built-in/ }),
    ).toBeTruthy()
    const support = app.getByRole('button', { name: /^Support.*2 permissions/ })
    expect(support.textContent).not.toContain('Built-in')
    expect(app.queryByText('Editor')).toBeNull()
    expect(board.getByText('Editor')).toBeTruthy()
  })

  it('shows what a group allows after a click, and hides it again', async () => {
    const user = userEvent.setup()
    showPage()
    const row = await screen.findByRole('button', { name: /^Auditor/ })
    // Hidden elements are not found by role.
    const allowed = () =>
      screen
        .queryAllByRole('heading', { level: 3 })
        .map((title) => title.parentElement?.textContent)
    expect(allowed()).toEqual([])

    await user.click(row)
    expect(row.getAttribute('aria-expanded')).toBe('true')
    expect(allowed()).toEqual(['AdministrationView the list of users'])

    await user.click(row)
    expect(allowed()).toEqual([])
  })

  it.each<[PermissionKey[], string[]]>([
    [['group.update'], ['Edit group']],
    [['group.delete'], ['Delete group']],
    [
      ['group.update', 'group.delete'],
      ['Edit group', 'Delete group'],
    ],
  ])('with %j the menu has %j', async (permissions, expected) => {
    myPermissions = ['group.view', ...permissions]
    const user = userEvent.setup()
    showPage()

    // Only the custom group has a menu.
    const buttons = await screen.findAllByRole('button', {
      name: /^Actions for/,
    })
    expect(buttons).toHaveLength(1)
    await user.click(buttons[0])
    expect(
      screen.getAllByRole('menuitem').map((item) => item.textContent),
    ).toEqual(expected)
    expect(screen.queryByRole('button', { name: 'Create group' })).toBeNull()
  })

  it('has no actions for somebody who can only look', async () => {
    myPermissions = ['group.view']
    showPage()
    await screen.findByText('Support')
    expect(screen.queryByRole('button', { name: /Actions|Create/ })).toBeNull()
  })

  it('can load again after an error', async () => {
    let broken = true
    server.use(
      http.get('/api/v1/admin/permissions', () =>
        broken ? HttpResponse.error() : HttpResponse.json(PERMISSIONS),
      ),
    )
    const user = userEvent.setup()
    showPage()
    const button = await screen.findByRole('button', { name: 'Try again' })
    broken = false
    await user.click(button)

    expect(await screen.findByText('Support')).toBeTruthy()
  })
})

// Is this message between the name and the first permission?
function isUnderTheName(message: HTMLElement) {
  const { DOCUMENT_POSITION_FOLLOWING: AFTER } = Node
  const name = screen.getByLabelText('Name')
  const firstPermission = screen.getByLabelText('Delete cards')
  return (
    (name.compareDocumentPosition(message) & AFTER) !== 0 &&
    (message.compareDocumentPosition(firstPermission) & AFTER) !== 0
  )
}

describe('who has a group', () => {
  it('links to the users of a group for the whole app, not of a role on a board', async () => {
    showPage()
    const link = await screen.findByRole('link', { name: 'See users: Auditor' })
    expect(link.getAttribute('href')).toBe('/admin/users?group_id=id-Auditor')
    expect(
      screen.getByRole('link', { name: 'See users: Support' }),
    ).toBeTruthy()
    expect(screen.queryByRole('link', { name: 'See users: Editor' })).toBeNull()
  })

  it('has no links for somebody who may not see the users', async () => {
    myPermissions = ['group.view', 'group.create']
    showPage()
    // This button comes with the permissions, so they are here.
    await screen.findByRole('button', { name: 'Create group' })
    expect(await screen.findByText('Auditor')).toBeTruthy()
    expect(screen.queryByRole('link', { name: /See users/ })).toBeNull()
  })
})

describe('creating', () => {
  async function openForm() {
    const user = userEvent.setup()
    showPage()
    await user.click(
      await screen.findByRole('button', { name: 'Create group' }),
    )
    return { user, form: within(await screen.findByRole('dialog')) }
  }

  it('saves the name and the permissions', async () => {
    const { user, form } = await openForm()
    await user.type(form.getByLabelText('Name'), ' Help desk ')
    await user.click(form.getByLabelText('Delete cards'))
    await user.click(form.getByLabelText('Edit any user'))
    // Changed their mind.
    await user.click(form.getByLabelText('Delete cards'))
    await user.click(form.getByRole('button', { name: 'Create' }))

    expect(await screen.findByText('Group created.')).toBeTruthy()
    expect(calls).toEqual([
      ['create', { name: 'Help desk', permissions: ['user.update'] }],
    ])
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(screen.getByText('Help desk')).toBeTruthy()
  })

  it('needs a name and at least one permission', async () => {
    const { user, form } = await openForm()
    await user.type(form.getByLabelText('Name'), '  ')
    await user.click(form.getByRole('button', { name: 'Create' }))

    expect(await form.findByText('Enter a name.')).toBeTruthy()
    expect(form.getByText('Choose at least one permission.')).toBeTruthy()
    expect(calls).toEqual([])
  })

  it('scrolls up to the message under the name', async () => {
    const { user, form } = await openForm()
    // From now on: the menu of the admin pages scrolls too, when the page opens.
    const scroll = vi.spyOn(HTMLElement.prototype, 'scrollIntoView')
    await user.type(form.getByLabelText('Name'), 'Support')
    await user.click(form.getByRole('button', { name: 'Create' }))

    const message = await form.findByText('Choose at least one permission.')
    expect(isUnderTheName(message)).toBe(true)
    expect(scroll).toHaveBeenCalledTimes(1)
    scroll.mockRestore()
  })

  it('scrolls the menu to the open page, for phones', async () => {
    const scroll = vi.spyOn(HTMLElement.prototype, 'scrollIntoView')
    await openForm()
    expect(scroll.mock.contexts).toEqual([
      screen.getByRole('link', { name: 'Groups', hidden: true }),
    ])
    scroll.mockRestore()
  })

  it('selects a whole section with one click, and clears it again', async () => {
    const { user, form } = await openForm()
    const section = within(form.getByRole('group', { name: 'Administration' }))
    const ticked = () =>
      form
        .getAllByRole('checkbox', { checked: true })
        .map((box) => box.getAttribute('id'))
    await user.type(form.getByLabelText('Name'), 'Help desk')
    await user.click(form.getByLabelText('Delete cards'))
    // One is already ticked: it must not be sent twice.
    await user.click(form.getByLabelText('Edit any user'))

    await user.click(section.getByRole('button', { name: 'Select all' }))
    expect(ticked()).toHaveLength(3)

    // Only this section is cleared.
    await user.click(section.getByRole('button', { name: 'Clear' }))
    expect(ticked()).toEqual(['permission-card.delete'])

    await user.click(form.getByLabelText('Edit any user'))
    await user.click(section.getByRole('button', { name: 'Select all' }))
    await user.click(form.getByRole('button', { name: 'Create' }))
    await screen.findByText('Group created.')
    expect(calls).toEqual([
      [
        'create',
        {
          name: 'Help desk',
          permissions: ['card.delete', 'user.view', 'user.update'],
        },
      ],
    ])
  })

  it('gives every section its name, also one with a space', async () => {
    server.use(
      http.get('/api/v1/admin/permissions', () =>
        HttpResponse.json([
          { key: 'member.manage', description: 'Manage members' },
        ]),
      ),
    )
    const { form } = await openForm()
    expect(form.getByRole('group', { name: 'Board members' })).toBeTruthy()
  })

  it('"Select all" skips what you do not have', async () => {
    myPermissions = ['group.view', 'group.create', 'user.view']
    const { user, form } = await openForm()
    // Nothing to select in "Cards", so there is one button and not two.
    const button = form.getByRole('button', { name: /Select all|Clear/ })
    await user.click(button)

    expect(button.textContent).toBe('Clear')
    expect(
      form.getAllByRole('checkbox', { checked: true }).map((box) => box.id),
    ).toEqual(['permission-user.view'])
  })

  it('locks a permission that you do not have, and says why', async () => {
    myPermissions = ['group.view', 'group.create', 'user.view']
    const { form } = await openForm()
    const isDisabled = (label: string) =>
      form.getByLabelText<HTMLButtonElement>(label).disabled

    expect(isDisabled('Delete cards')).toBe(true)
    expect(isDisabled('Edit any user')).toBe(true)
    expect(isDisabled('View the list of users')).toBe(false)
    expect(form.getAllByText('You do not have this permission.')).toHaveLength(
      2,
    )
  })

  it('stays open and says why when the API refuses', async () => {
    const message = 'There is already a group with this name.'
    server.use(
      http.post('/api/v1/admin/groups', () => refuse(409, 'conflict', message)),
    )
    const { user, form } = await openForm()
    // From now on: the menu of the admin pages scrolls too, when the page opens.
    const scroll = vi.spyOn(HTMLElement.prototype, 'scrollIntoView')
    await user.type(form.getByLabelText('Name'), 'Support')
    await user.click(form.getByLabelText('Delete cards'))
    await user.click(form.getByRole('button', { name: 'Create' }))

    expect(isUnderTheName(await form.findByText(message))).toBe(true)
    expect(scroll).toHaveBeenCalledTimes(1)
    scroll.mockRestore()
  })
})

describe('changing a custom group', () => {
  async function openWindow(action: string) {
    const user = userEvent.setup()
    showPage()
    await user.click(
      await screen.findByRole('button', { name: 'Actions for Support' }),
    )
    await user.click(screen.getByRole('menuitem', { name: action }))
    return { user, dialog: within(await screen.findByRole('dialog')) }
  }

  it('sends the whole new list of permissions', async () => {
    const { user, dialog } = await openWindow('Edit group')
    const save = dialog.getByRole<HTMLButtonElement>('button', { name: 'Save' })
    expect(save.disabled).toBe(true)

    await user.click(dialog.getByLabelText('Edit any user'))
    await user.click(save)

    expect(await screen.findByText('Group saved.')).toBeTruthy()
    expect(calls).toEqual([
      [
        'update',
        'id-Support',
        {
          name: 'Support',
          permissions: ['card.delete', 'user.view', 'user.update'],
        },
      ],
    ])
  })

  it('sends a permission that was swapped for another one', async () => {
    const { user, dialog } = await openWindow('Edit group')
    await user.click(dialog.getByLabelText('Delete cards'))
    await user.click(dialog.getByLabelText('Edit any user'))
    await user.click(dialog.getByRole('button', { name: 'Save' }))

    await screen.findByText('Group saved.')
    expect(calls).toEqual([
      [
        'update',
        'id-Support',
        { name: 'Support', permissions: ['user.view', 'user.update'] },
      ],
    ])
  })

  it('sends only the name when only the name changed', async () => {
    const { user, dialog } = await openWindow('Edit group')
    await user.type(dialog.getByLabelText('Name'), ' team')
    await user.click(dialog.getByRole('button', { name: 'Save' }))

    expect(await screen.findByText('Support team')).toBeTruthy()
    expect(calls).toEqual([['update', 'id-Support', { name: 'Support team' }]])
  })

  it('can take out a permission that you do not have', async () => {
    myPermissions = ['group.view', 'group.update']
    const { user, dialog } = await openWindow('Edit group')
    const box = dialog.getByLabelText<HTMLButtonElement>('Delete cards')
    expect(
      dialog.getByLabelText<HTMLButtonElement>('Edit any user').disabled,
    ).toBe(true)

    await user.click(box)
    expect(box.getAttribute('aria-checked')).toBe('false')
    // It can be put back: it is still in the saved group.
    expect(box.disabled).toBe(false)

    await user.click(dialog.getByRole('button', { name: 'Save' }))
    await screen.findByText('Group saved.')
    expect(calls).toEqual([
      ['update', 'id-Support', { name: 'Support', permissions: ['user.view'] }],
    ])
  })

  it('changes the menus at once when you are in the group yourself', async () => {
    const { user, dialog } = await openWindow('Edit group')
    await user.click(dialog.getByLabelText('View the list of users'))
    // The API answers with less from now on.
    myPermissions = ['group.view']
    await user.click(dialog.getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(screen.queryByRole('link', { name: 'Users' })).toBeNull(),
    )
    expect(
      screen.queryByRole('button', { name: 'Actions for Support' }),
    ).toBeNull()
  })

  it('asks before it deletes, and says why when the API refuses', async () => {
    const message =
      'Some users still have this group. Take it away from them first.'
    const { user, dialog } = await openWindow('Delete group')
    expect(calls).toEqual([])

    server.use(
      http.delete(
        '/api/v1/admin/groups/:id',
        () => refuse(409, 'conflict', message),
        { once: true },
      ),
    )
    const button = dialog.getByRole('button', { name: 'Delete group' })
    await user.click(button)
    expect(await dialog.findByText(message)).toBeTruthy()

    await user.click(button)
    expect(await screen.findByText('Group deleted.')).toBeTruthy()
    expect(calls).toEqual([['delete', 'id-Support']])
    expect(screen.queryByText('Support')).toBeNull()
  })
})
