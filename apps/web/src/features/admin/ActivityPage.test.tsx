// @vitest-environment jsdom
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { startSession } from '@/lib/session-store'
import { renderWithQuery } from '@/test/render'
import { resetSession } from '@/test/session'
import { server, startFakeApi } from '@/test/server'

import { ActivityPage } from './ActivityPage'
import type { Activity } from './admin-api'
import { RequirePermission } from './RequirePermission'

startFakeApi()

const NAMES = { ada: 'Ada', sara: 'Sara', roadmap: 'Roadmap' }
const HALF_A_MINUTE = 30_000

function change(title: string, changes: Partial<Activity> = {}): Activity {
  return {
    id: `id-${title}`,
    event: 'card.deleted',
    board_id: 'roadmap',
    actor_id: 'ada',
    payload: { card_id: 'gone', title },
    created_at: '2026-12-23T11:05:00Z',
    ...changes,
  }
}

function logInWith(permissions: string[]) {
  server.use(
    http.get('/api/v1/users/me', () =>
      HttpResponse.json({ id: 'root', display_name: 'Root', permissions }),
    ),
  )
}

// The fake API answers with these changes, and `older` after "Show more". Returns the filters
// of every call.
function answerWith(newest: Activity[], older?: Activity[]) {
  const asked: string[] = []
  server.use(
    http.get('/api/v1/admin/activity', ({ request }) => {
      const params = new URL(request.url).searchParams
      asked.push(params.toString())
      const isOlder = params.has('before')
      return HttpResponse.json({
        activities: isOlder ? older : newest,
        names: NAMES,
        has_more: !isOlder && older !== undefined,
      })
    }),
  )
  return asked
}

function showPage(search = '') {
  const router = createMemoryRouter(
    [
      {
        element: <RequirePermission permission="activity.read" />,
        children: [{ path: '/admin/activity', element: <ActivityPage /> }],
      },
    ],
    { initialEntries: [`/admin/activity${search}`] },
  )
  renderWithQuery(<RouterProvider router={router} />)
  return router
}

const row = async (title: string) => {
  const item = (await screen.findByText(new RegExp(`"${title}"`))).closest('li')
  if (!item) throw new Error(`${title} is not in a row.`)
  return within(item)
}
const click = (name: string) =>
  fireEvent.click(screen.getByRole('button', { name }))

beforeEach(() => {
  // Only the clock of the 30 seconds is fake. The rest of the time goes on as usual.
  vi.useFakeTimers({ shouldAdvanceTime: true })
  resetSession()
  startSession('token-123')
  logInWith(['activity.read'])
  server.use(
    http.get('/api/v1/users/me/settings', () =>
      HttpResponse.json({
        theme: 'light',
        time_zone: 'Asia/Amman',
        date_format: 'DD/MM/YYYY',
        dashboard_sort: 'name',
      }),
    ),
  )
})
afterEach(() => vi.useRealTimers())

const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))

describe('the list', () => {
  it('needs the permission, and does not ask for the log without it', async () => {
    logInWith(['user.view'])
    const asked = answerWith([])
    showPage()
    expect(
      await screen.findByText("You don't have access to this page."),
    ).toBeTruthy()
    expect(asked).toEqual([])
  })

  it('shows who did what, where and when, in the time zone of the user', async () => {
    answerWith([change('Old')])
    showPage()
    const item = await row('Old')
    expect(item.getByText('Ada')).toBeTruthy()
    expect(item.getByText(/deleted the card "Old"/)).toBeTruthy()
    expect(item.getByText('Roadmap')).toBeTruthy()
    expect(item.getByText('23/12/2026 14:05')).toBeTruthy()
  })

  it('has no link for a deleted account, and no board for an admin event', async () => {
    answerWith([
      change('Old', { actor_id: null }),
      change('Help', {
        event: 'group.deleted',
        board_id: null,
        payload: { name: 'Help' },
      }),
    ])
    showPage()
    const deleted = await row('Old')
    expect(deleted.getByText('Deleted user')).toBeTruthy()
    expect(deleted.queryByRole('link', { name: 'Deleted user' })).toBeNull()
    expect((await row('Help')).getAllByRole('link')).toHaveLength(1)
  })

  it('says when there is nothing', async () => {
    answerWith([])
    showPage()
    expect(await screen.findByText('No activity to show.')).toBeTruthy()
  })

  it('shows an error, and "Refresh" tries again', async () => {
    server.use(http.get('/api/v1/admin/activity', () => HttpResponse.error()))
    showPage()
    expect((await screen.findByRole('alert')).textContent).toContain(
      'Cannot reach the server',
    )
    answerWith([change('Old')])
    click('Refresh')
    expect(await row('Old')).toBeTruthy()
    expect(screen.queryByRole('alert')).toBeNull()
  })
})

describe('the filters', () => {
  it('filters by a click on the user and on the board, and back', async () => {
    const asked = answerWith([change('Old')])
    const router = showPage()

    fireEvent.click((await row('Old')).getByRole('link', { name: 'Ada' }))
    await waitFor(() => expect(asked.at(-1)).toBe('actor_id=ada'))
    fireEvent.click((await row('Old')).getByRole('link', { name: 'Roadmap' }))
    await waitFor(() =>
      expect(asked.at(-1)).toBe('board_id=roadmap&actor_id=ada'),
    )
    expect(router.state.location.search).toBe('?actor_id=ada&board_id=roadmap')

    // Only the filter that was clicked goes away.
    click('User: Ada (remove this filter)')
    await waitFor(() => expect(asked.at(-1)).toBe('board_id=roadmap'))
    click('Board: Roadmap (remove this filter)')
    await waitFor(() => expect(asked.at(-1)).toBe(''))
    expect(screen.queryByText(/^(User|Board): /)).toBeNull()
  })

  it('filters by the type of change, and all again', async () => {
    const asked = answerWith([change('Old')])
    const router = showPage('?actor_id=ada')
    await row('Old')

    const choose = async (name: string) => {
      fireEvent.keyDown(
        screen.getByRole('combobox', { name: 'Type of change' }),
        { key: 'Enter' },
      )
      fireEvent.keyDown(await screen.findByRole('option', { name }), {
        key: 'Enter',
      })
    }
    await choose('Card moved')
    await waitFor(() =>
      expect(asked.at(-1)).toBe('actor_id=ada&event=card.moved'),
    )
    await choose('All changes')
    await waitFor(() => expect(asked.at(-1)).toBe('actor_id=ada'))
    expect(router.state.location.search).toBe('?actor_id=ada')
  })

  it('reads the filters from the address, and ignores an unknown event', async () => {
    const asked = answerWith([])
    showPage('?board_id=gone&event=card.exploded')
    // The API sends no name for a board that never existed.
    expect(await screen.findByText('Board: Unknown board')).toBeTruthy()
    expect(asked).toEqual(['board_id=gone'])
    expect(
      screen.getByRole('combobox', { name: 'Type of change' }).textContent,
    ).toBe('All changes')
  })
})

describe('new changes', () => {
  it('come every 30 seconds, with the same filters', async () => {
    answerWith([change('First')])
    showPage('?actor_id=ada')
    await row('First')
    expect(screen.getByText('Updates every 30 seconds')).toBeTruthy()

    const asked = answerWith([change('Second'), change('First')])
    await wait(HALF_A_MINUTE - 5_000)
    expect(asked).toEqual([])
    await wait(6_000)
    expect(await row('Second')).toBeTruthy()
    expect(asked).toEqual(['actor_id=ada'])
    // The toast is only for the button.
    expect(screen.queryByText('Activity log refreshed.')).toBeNull()
  })

  it('come at once with "Refresh"', async () => {
    answerWith([change('First')])
    showPage()
    await row('First')
    answerWith([change('Second')])
    click('Refresh')
    expect(await row('Second')).toBeTruthy()
    expect(await screen.findByText('Activity log refreshed.')).toBeTruthy()
  })

  it('wait after "Show more", until "Refresh"', async () => {
    const asked = answerWith([change('First')], [change('Older')])
    showPage()
    await row('First')
    click('Show more')
    await row('Older')
    expect(asked).toEqual(['', 'before=id-First'])
    expect(screen.queryByRole('button', { name: 'Show more' })).toBeNull()

    expect(screen.getByText('Automatic updates are paused')).toBeTruthy()
    await wait(HALF_A_MINUTE * 2)
    // Coming back to the tab must not load everything again either.
    act(() => void window.dispatchEvent(new Event('visibilitychange')))
    await wait(1_000)
    expect(asked).toHaveLength(2)

    click('Refresh')
    expect(await screen.findByText('Updates every 30 seconds')).toBeTruthy()
    await waitFor(() => expect(asked).toHaveLength(3))
    expect(asked.at(-1)).toBe('')
    expect(screen.queryByText(/"Older"/)).toBeNull()
    await wait(HALF_A_MINUTE + 1_000)
    expect(asked).toHaveLength(4)
  })

  it('that cannot be loaded leave the rows, and only "Refresh" says so', async () => {
    answerWith([change('First')])
    showPage()
    await row('First')
    let calls = 0
    server.use(
      http.get('/api/v1/admin/activity', () => {
        calls += 1
        return HttpResponse.error()
      }),
    )
    await wait(HALF_A_MINUTE + 1_000)
    expect(calls).toBe(1)
    expect(screen.queryByText(/Cannot reach the server/)).toBeNull()

    click('Refresh')
    expect(await screen.findByText(/Cannot reach the server/)).toBeTruthy()
    expect(screen.queryByText('Activity log refreshed.')).toBeNull()
    expect(await row('First')).toBeTruthy()
  })
})
