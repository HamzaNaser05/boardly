// @vitest-environment jsdom
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import { startSession } from '@/lib/session-store'
import { renderWithQuery } from '@/test/render'
import { resetSession } from '@/test/session'
import { server, startFakeApi } from '@/test/server'

import type { AdminUser, Group } from './admin-api'
import { RequirePermission } from './RequirePermission'
import { UsersPage } from './UsersPage'

startFakeApi()

const USERS_URL = '/api/v1/admin/users'
const USER_GROUP = { id: 'group-user', name: 'User', is_builtin: true }

function makeUser(name: string, changes: Partial<AdminUser> = {}): AdminUser {
  return {
    id: `id-${name}`,
    email: `${name.toLowerCase()}@example.com`,
    display_name: name,
    is_verified: true,
    is_active: true,
    created_at: '2026-12-20T09:00:00Z',
    groups: [USER_GROUP],
    ...changes,
  }
}

const ROOT = makeUser('Root')

function logInWith(permissions: string[]) {
  server.use(
    http.get('/api/v1/users/me', () =>
      HttpResponse.json({ ...ROOT, permissions }),
    ),
  )
}

// The fake API answers with these users, whatever the search. Returns the addresses it was asked.
function answerWith(users: AdminUser[], hasMore = false) {
  const asked: URLSearchParams[] = []
  server.use(
    http.get(USERS_URL, ({ request }) => {
      asked.push(new URL(request.url).searchParams)
      return HttpResponse.json({ users, has_more: hasMore })
    }),
  )
  return asked
}

const showPage = (path = '/admin/users') =>
  renderWithQuery(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route element={<RequirePermission permission="user.view" />}>
          <Route path="/admin/users" element={<UsersPage />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  )

// The row of one user, found by their email.
async function rowOf(email: string) {
  const row = (await screen.findByText(email)).closest('li')
  if (!row) throw new Error(`${email} is not in a row.`)
  return within(row)
}

const searchBox = () =>
  screen.findByRole('searchbox', { name: 'Search by name or email' })

beforeEach(() => {
  resetSession()
  startSession('token-123')
  logInWith(['user.view'])
})

describe('who may open the page', () => {
  it('says so to a user without the permission, and does not ask for the users', async () => {
    logInWith(['board.create'])
    const asked = answerWith([ROOT])
    showPage()

    expect(
      await screen.findByText("You don't have access to this page."),
    ).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Go to your boards' })).toBeTruthy()
    expect(asked).toHaveLength(0)
  })

  it('does not say "no access" when the user could not be loaded', async () => {
    server.use(http.get('/api/v1/users/me', () => HttpResponse.error()))
    answerWith([ROOT])
    const user = userEvent.setup()
    showPage()

    expect((await screen.findByRole('alert')).textContent).toContain(
      'Cannot reach the server',
    )
    expect(screen.queryByText("You don't have access to this page.")).toBeNull()

    logInWith(['user.view'])
    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await screen.findByText('root@example.com')).toBeTruthy()
  })
})

describe('the list', () => {
  it('shows the groups and only the statuses that need attention', async () => {
    answerWith([
      ROOT,
      makeUser('Ada', {
        is_verified: false,
        is_active: false,
        groups: [USER_GROUP, { id: 'g', name: 'Support', is_builtin: false }],
      }),
    ])
    showPage()

    const ada = await rowOf('ada@example.com')
    expect(ada.getByText('Ada')).toBeTruthy()
    for (const badge of ['Not verified', 'Deactivated', 'User', 'Support']) {
      expect(ada.getByText(badge)).toBeTruthy()
    }
    expect(ada.queryByText('(you)')).toBeNull()

    const root = await rowOf('root@example.com')
    expect(root.getByText('(you)')).toBeTruthy()
    expect(root.queryByText('Not verified')).toBeNull()
    expect(root.queryByText('Deactivated')).toBeNull()
  })

  it('loads the next page after the last user', async () => {
    const asked: (string | null)[] = []
    server.use(
      http.get(USERS_URL, ({ request }) => {
        const before = new URL(request.url).searchParams.get('before')
        asked.push(before)
        return before
          ? HttpResponse.json({ users: [makeUser('Cleo')], has_more: false })
          : HttpResponse.json({
              users: [makeUser('Ada'), makeUser('Bob')],
              has_more: true,
            })
      }),
    )
    const user = userEvent.setup()
    showPage()

    await user.click(await screen.findByRole('button', { name: 'Show more' }))

    await screen.findByText('cleo@example.com')
    expect(asked).toEqual([null, 'id-Bob'])
    expect(screen.getByText('ada@example.com')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Show more' })).toBeNull()
  })

  it('keeps the users when the next page fails, and can load again', async () => {
    server.use(
      http.get(USERS_URL, ({ request }) =>
        new URL(request.url).searchParams.has('before')
          ? HttpResponse.error()
          : HttpResponse.json({ users: [makeUser('Ada')], has_more: true }),
      ),
    )
    const user = userEvent.setup()
    showPage()

    await user.click(await screen.findByRole('button', { name: 'Show more' }))

    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(screen.getByText('ada@example.com')).toBeTruthy()

    answerWith([makeUser('Dora')])
    await user.click(
      screen.getByRole('button', { name: 'Load the users again' }),
    )

    expect(await screen.findByText('dora@example.com')).toBeTruthy()
    expect(screen.queryByRole('alert')).toBeNull()
  })
})

describe('the search', () => {
  it('asks the API once, after the user stops typing', async () => {
    const asked = answerWith([makeUser('Ada')])
    const user = userEvent.setup()
    showPage()
    await screen.findByText('ada@example.com')

    await user.type(await searchBox(), ' ada+test@ ')

    await waitFor(() => expect(asked).toHaveLength(2))
    // The spaces are gone, and the + is still a +.
    expect(asked.map((params) => params.get('search'))).toEqual([
      null,
      'ada+test@',
    ])
  })

  it('keeps the old users on the page until the new ones are here', async () => {
    let answer = () => {}
    const waiting = new Promise<void>((resolve) => (answer = resolve))
    server.use(
      http.get(USERS_URL, async ({ request }) => {
        if (!new URL(request.url).searchParams.has('search')) {
          return HttpResponse.json({
            users: [makeUser('Ada')],
            has_more: false,
          })
        }
        searched = true
        await waiting
        return HttpResponse.json({ users: [], has_more: false })
      }),
    )
    let searched = false
    const user = userEvent.setup()
    showPage()
    await screen.findByText('ada@example.com')

    await user.type(await searchBox(), 'zzz')
    await waitFor(() => expect(searched).toBe(true))
    expect(screen.getByText('ada@example.com')).toBeTruthy()

    answer()
    expect(await screen.findByText('No user matches your search.')).toBeTruthy()
    expect(screen.queryByText('ada@example.com')).toBeNull()
  })
})

describe('the group filter', () => {
  const makeGroup = (name: string, scope: Group['scope']): Group => ({
    id: `group-${name}`,
    name,
    scope,
    is_builtin: true,
    permissions: [],
  })
  const groupBox = () => screen.findByRole('combobox', { name: 'Group' })

  beforeEach(() => {
    logInWith(['user.view', 'group.view'])
    server.use(
      http.get('/api/v1/admin/groups', () =>
        HttpResponse.json([
          makeGroup('Auditor', 'system'),
          makeGroup('Super Admin', 'system'),
          makeGroup('Editor', 'board'),
        ]),
      ),
    )
  })

  it('shows the users of the chosen group, and everybody again', async () => {
    const asked = answerWith([ROOT])
    const user = userEvent.setup()
    showPage()
    expect((await groupBox()).textContent).toBe('All groups')

    await user.click(await groupBox())
    // Only the groups for the whole app.
    expect(
      (await screen.findAllByRole('option')).map((item) => item.textContent),
    ).toEqual(['All groups', 'Auditor', 'Super Admin'])
    await user.click(screen.getByRole('option', { name: 'Auditor' }))
    await waitFor(() => expect(asked).toHaveLength(2))

    // The search counts together with the group.
    await user.type(await searchBox(), 'ada')
    await waitFor(() => expect(asked).toHaveLength(3))
    await user.click(await groupBox())
    await user.click(await screen.findByRole('option', { name: 'All groups' }))
    await waitFor(() => expect(asked).toHaveLength(4))
    expect(asked.map(String)).toEqual([
      '',
      'group_id=group-Auditor',
      'search=ada&group_id=group-Auditor',
      'search=ada',
    ])
  })

  it('starts with the group of the address, also for the next page', async () => {
    const asked = answerWith([ROOT], true)
    const user = userEvent.setup()
    showPage('/admin/users?group_id=group-Super Admin')
    await waitFor(async () =>
      expect((await groupBox()).textContent).toBe('Super Admin'),
    )
    await user.click(await screen.findByRole('button', { name: 'Show more' }))
    await waitFor(() => expect(asked).toHaveLength(2))
    expect(asked.map((params) => params.get('group_id'))).toEqual([
      'group-Super Admin',
      'group-Super Admin',
    ])
  })

  it('says when nobody has the group, and when the group is gone', async () => {
    answerWith([])
    showPage('/admin/users?group_id=deleted')
    expect(await screen.findByText('Nobody has this group.')).toBeTruthy()
    await waitFor(async () =>
      expect((await groupBox()).textContent).toBe('Unknown group'),
    )
  })

  it('is not there without the permission, and the address is ignored', async () => {
    logInWith(['user.view'])
    const asked = answerWith([ROOT])
    showPage('/admin/users?group_id=group-Auditor')
    expect(await screen.findByText('root@example.com')).toBeTruthy()
    expect(screen.queryByRole('combobox')).toBeNull()
    expect(asked.map(String)).toEqual([''])
  })
})
