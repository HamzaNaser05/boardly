// @vitest-environment jsdom
import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, it } from 'vitest'

import { startSession } from '@/lib/session-store'
import { renderPage } from '@/test/render'
import { resetSession } from '@/test/session'
import { server, startFakeApi } from '@/test/server'

import { SettingsPage } from './SettingsPage'

startFakeApi()

function answerUser(isVerified: boolean) {
  server.use(
    http.get('/api/v1/users/me', () =>
      HttpResponse.json({
        id: '2f9a2867-5383-416d-bbb1-4cc38ec66550',
        email: 'hamza@example.com',
        display_name: 'Hamza Naser',
        is_verified: isVerified,
        created_at: '2026-12-20T09:00:00Z',
      }),
    ),
  )
}

function apiError(status: number, code: string, message: string) {
  return HttpResponse.json(
    { error: { code, message, details: null, request_id: 'req-1' } },
    { status },
  )
}

beforeEach(() => {
  resetSession()
  startSession('token-123')
  // The Preferences card loads the settings too.
  server.use(
    http.get('/api/v1/users/me/settings', () =>
      HttpResponse.json({
        theme: 'system',
        time_zone: 'UTC',
        date_format: 'DD/MM/YYYY',
        dashboard_sort: 'last_activity',
      }),
    ),
  )
})

describe('SettingsPage while loading', () => {
  it('shows a placeholder in each card, and the real content when the data arrives', async () => {
    // Both answers wait until the test lets them go, so the loading state can be looked at.
    let release = () => {}
    const gate = new Promise<void>((resolve) => {
      release = resolve
    })
    server.use(
      http.get('/api/v1/users/me', async () => {
        await gate
        return HttpResponse.json({
          id: '2f9a2867-5383-416d-bbb1-4cc38ec66550',
          email: 'hamza@example.com',
          display_name: 'Hamza Naser',
          is_verified: true,
          created_at: '2026-12-20T09:00:00Z',
        })
      }),
      http.get('/api/v1/users/me/settings', async () => {
        await gate
        return HttpResponse.json({
          theme: 'system',
          time_zone: 'UTC',
          date_format: 'DD/MM/YYYY',
          dashboard_sort: 'last_activity',
        })
      }),
    )
    renderPage(<SettingsPage />, '/settings')

    // Account, Profile and Preferences each have one. The page frame is already there.
    expect(screen.getAllByRole('status')).toHaveLength(3)
    expect(screen.getByRole('heading', { name: 'Settings' })).toBeTruthy()
    expect(screen.queryByLabelText('Display name')).toBeNull()

    release()

    expect(await screen.findByLabelText('Display name')).toBeTruthy()
    expect(await screen.findByRole('combobox', { name: 'Theme' })).toBeTruthy()
    expect(screen.queryAllByRole('status')).toHaveLength(0)
  })
})

describe('SettingsPage account section', () => {
  it('shows the details and the "Verify account" button when not verified', async () => {
    answerUser(false)
    renderPage(<SettingsPage />, '/settings')

    expect(await screen.findByText('hamza@example.com')).toBeTruthy()
    // The name is edited in the Profile card, and the preferences are in their own card.
    expect(screen.getByLabelText<HTMLInputElement>('Display name').value).toBe(
      'Hamza Naser',
    )
    expect(await screen.findByRole('combobox', { name: 'Theme' })).toBeTruthy()
    expect(screen.getByText('Not verified')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Verify account' })).toBeTruthy()
  })

  it('has no button when the account is verified', async () => {
    answerUser(true)
    renderPage(<SettingsPage />, '/settings')

    expect(await screen.findByText('Verified')).toBeTruthy()
    expect(screen.queryByRole('button', { name: /verify account/i })).toBeNull()
  })

  it('sends the email only when the button is pressed', async () => {
    answerUser(false)
    let sent = 0
    server.use(
      http.post('/api/v1/auth/send-verification-email', () => {
        sent += 1
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const user = userEvent.setup()
    renderPage(<SettingsPage />, '/settings')

    const button = await screen.findByRole('button', { name: 'Verify account' })
    expect(sent).toBe(0)
    await user.click(button)

    expect(
      await screen.findByText('Email sent. Check your inbox.'),
    ).toBeTruthy()
    expect(sent).toBe(1)
    expect(screen.getByRole('button', { name: 'Send again' })).toBeTruthy()
  })

  it('shows the API message when the email was asked for too soon', async () => {
    answerUser(false)
    server.use(
      http.post('/api/v1/auth/send-verification-email', () =>
        apiError(
          429,
          'too_many_requests',
          'Please wait a minute before asking for another email.',
        ),
      ),
    )
    const user = userEvent.setup()
    renderPage(<SettingsPage />, '/settings')

    await user.click(
      await screen.findByRole('button', { name: 'Verify account' }),
    )

    expect(
      await screen.findByText('Please wait a minute', { exact: false }),
    ).toBeTruthy()
  })

  it('shows the same error once, even when the button is pressed again', async () => {
    answerUser(false)
    server.use(
      http.post('/api/v1/auth/send-verification-email', () =>
        apiError(
          429,
          'too_many_requests',
          'Please wait a minute before asking for another email.',
        ),
      ),
    )
    const user = userEvent.setup()
    renderPage(<SettingsPage />, '/settings')

    const button = await screen.findByRole('button', { name: 'Verify account' })
    await user.click(button)
    await screen.findByText('Please wait a minute', { exact: false })
    await user.click(button)

    // The second answer replaces the first toast: there is still only one.
    await new Promise((resolve) => setTimeout(resolve, 100))
    expect(
      screen.getAllByText('Please wait a minute', { exact: false }),
    ).toHaveLength(1)
  })

  it('shows the API message when the mail server is down', async () => {
    answerUser(false)
    server.use(
      http.post('/api/v1/auth/send-verification-email', () =>
        apiError(
          503,
          'email_unavailable',
          'We could not send the email. Please try again later.',
        ),
      ),
    )
    const user = userEvent.setup()
    renderPage(<SettingsPage />, '/settings')

    await user.click(
      await screen.findByRole('button', { name: 'Verify account' }),
    )

    expect(
      await screen.findByText('We could not send the email', { exact: false }),
    ).toBeTruthy()
    // The user can press the button again at once.
    const button = screen.getByRole<HTMLButtonElement>('button', {
      name: 'Verify account',
    })
    expect(button.disabled).toBe(false)
  })

  it('updates the page when the account turns out to be verified already', async () => {
    let verified = false
    server.use(
      http.get('/api/v1/users/me', () =>
        HttpResponse.json({
          id: '2f9a2867-5383-416d-bbb1-4cc38ec66550',
          email: 'hamza@example.com',
          display_name: 'Hamza Naser',
          is_verified: verified,
          created_at: '2026-12-20T09:00:00Z',
        }),
      ),
      http.post('/api/v1/auth/send-verification-email', () => {
        // The user verified in another tab while this page was open.
        verified = true
        return apiError(
          409,
          'already_verified',
          'Your account is already verified.',
        )
      }),
    )
    const user = userEvent.setup()
    renderPage(<SettingsPage />, '/settings')

    await user.click(
      await screen.findByRole('button', { name: 'Verify account' }),
    )

    expect(await screen.findByText('Verified')).toBeTruthy()
    expect(screen.queryByRole('button', { name: /verify account/i })).toBeNull()
  })
})
