// @vitest-environment jsdom
import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, it } from 'vitest'

import { useCurrentUser } from '@/features/auth/useCurrentUser'
import { startSession } from '@/lib/session-store'
import { renderWithQuery } from '@/test/render'
import { resetSession } from '@/test/session'
import { server, startFakeApi } from '@/test/server'

import { ProfileCard } from './ProfileCard'

startFakeApi()

// Stands for the header: it shows the name from the same cached user.
function NameInHeader() {
  const { data: user } = useCurrentUser()
  return <p data-testid="header-name">{user?.display_name}</p>
}

function renderCard() {
  return renderWithQuery(
    <>
      <NameInHeader />
      <ProfileCard />
    </>,
  )
}

// A fake API that holds the user, like the real one: PATCH trims and saves the name.
function fakeUserApi() {
  let name = 'Hamza Naser'
  const patchBodies: unknown[] = []
  const toUser = () => ({
    id: '2f9a2867-5383-416d-bbb1-4cc38ec66550',
    email: 'hamza@example.com',
    display_name: name,
    is_verified: true,
    created_at: '2026-12-20T09:00:00Z',
  })
  server.use(
    http.get('/api/v1/users/me', () => HttpResponse.json(toUser())),
    http.patch('/api/v1/users/me', async ({ request }) => {
      const body = (await request.json()) as { display_name: string }
      patchBodies.push(body)
      name = body.display_name.trim()
      return HttpResponse.json(toUser())
    }),
  )
  return patchBodies
}

beforeEach(() => {
  resetSession()
  startSession('token-123')
})

describe('ProfileCard', () => {
  it('shows the current name, and Save is off until it is edited', async () => {
    fakeUserApi()
    renderCard()

    const field = await screen.findByLabelText<HTMLInputElement>('Display name')
    expect(field.value).toBe('Hamza Naser')
    expect(
      screen.getByRole('button', { name: 'Save' }).hasAttribute('disabled'),
    ).toBe(true)
  })

  it('saves the new name, and the header shows it at once', async () => {
    const patchBodies = fakeUserApi()
    const user = userEvent.setup()
    renderCard()

    const field = await screen.findByLabelText('Display name')
    await user.clear(field)
    await user.type(field, 'Hamza Ali')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(await screen.findByText('Name saved.')).toBeTruthy()
    expect(patchBodies).toEqual([{ display_name: 'Hamza Ali' }])
    expect(screen.getByTestId('header-name').textContent).toBe('Hamza Ali')
    // Saved, so there is nothing left to save.
    expect(
      screen.getByRole('button', { name: 'Save' }).hasAttribute('disabled'),
    ).toBe(true)
  })

  it('removes spaces at both ends before sending', async () => {
    const patchBodies = fakeUserApi()
    const user = userEvent.setup()
    renderCard()

    const field = await screen.findByLabelText('Display name')
    await user.clear(field)
    await user.type(field, '   Sara Ali   ')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    await screen.findByText('Name saved.')
    expect(patchBodies).toEqual([{ display_name: 'Sara Ali' }])
  })

  it('does not send an empty name', async () => {
    const patchBodies = fakeUserApi()
    const user = userEvent.setup()
    renderCard()

    const field = await screen.findByLabelText('Display name')
    await user.clear(field)
    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(await screen.findByText('Enter your name.')).toBeTruthy()
    expect(patchBodies).toEqual([])
    // A rule the user must fix stays under the field (the field points to it), not in a toast.
    expect(screen.getByText('Enter your name.').id).toBe('display-name-error')
  })

  it('does not send a name that is too long', async () => {
    const patchBodies = fakeUserApi()
    const user = userEvent.setup()
    renderCard()

    const field = await screen.findByLabelText('Display name')
    await user.clear(field)
    await user.click(field)
    await user.paste('a'.repeat(101))
    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(await screen.findByText('Use at most 100 characters.')).toBeTruthy()
    expect(patchBodies).toEqual([])
  })

  it('shows an error and keeps the typed name when the server cannot be reached', async () => {
    fakeUserApi()
    server.use(http.patch('/api/v1/users/me', () => HttpResponse.error()))
    const user = userEvent.setup()
    renderCard()

    const field = await screen.findByLabelText<HTMLInputElement>('Display name')
    await user.clear(field)
    await user.type(field, 'Hamza Ali')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(
      await screen.findByText('Cannot reach the server', { exact: false }),
    ).toBeTruthy()
    expect(field.value).toBe('Hamza Ali')
    expect(screen.getByTestId('header-name').textContent).toBe('Hamza Naser')
  })
})
