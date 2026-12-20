// @vitest-environment jsdom
import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, it } from 'vitest'

import { startSession } from '@/lib/session-store'
import { renderWithQuery } from '@/test/render'
import { resetSession } from '@/test/session'
import { server, startFakeApi } from '@/test/server'

import { PreferencesCard } from './PreferencesCard'
import type { Settings } from './settings-options'

startFakeApi()

const DEFAULTS: Settings = {
  theme: 'system',
  time_zone: 'UTC',
  date_format: 'DD/MM/YYYY',
  dashboard_sort: 'last_activity',
}

// A fake API that holds the settings, like the real one: a PATCH changes only its keys.
function fakeSettingsApi(initial: Settings = DEFAULTS) {
  let current = initial
  const patchBodies: unknown[] = []
  server.use(
    http.get('/api/v1/users/me/settings', () => HttpResponse.json(current)),
    http.patch('/api/v1/users/me/settings', async ({ request }) => {
      const body = (await request.json()) as Partial<Settings>
      patchBodies.push(body)
      current = { ...current, ...body }
      return HttpResponse.json(current)
    }),
  )
  return patchBodies
}

// Opens a dropdown by its label and picks an option.
async function pick(
  user: ReturnType<typeof userEvent.setup>,
  label: string,
  option: string,
) {
  await user.click(await screen.findByRole('combobox', { name: label }))
  await user.click(await screen.findByRole('option', { name: option }))
}

beforeEach(() => {
  resetSession()
  startSession('token-123')
})

describe('PreferencesCard', () => {
  it('shows the saved settings, and Save is off until something changes', async () => {
    fakeSettingsApi({ ...DEFAULTS, theme: 'dark', dashboard_sort: 'name' })
    renderWithQuery(<PreferencesCard />)

    const theme = await screen.findByRole('combobox', { name: 'Theme' })
    expect(theme.textContent).toContain('Dark')
    expect(
      screen.getByRole('combobox', { name: 'Sort my boards by' }).textContent,
    ).toContain('Name')
    expect(
      screen.getByRole('button', { name: 'Save' }).hasAttribute('disabled'),
    ).toBe(true)
  })

  it('sends nothing until Save is pressed', async () => {
    const patchBodies = fakeSettingsApi()
    const user = userEvent.setup({ delay: null })
    renderWithQuery(<PreferencesCard />)

    await pick(user, 'Theme', 'Dark')

    expect(patchBodies).toEqual([])
    expect(
      screen.getByRole('button', { name: 'Save' }).hasAttribute('disabled'),
    ).toBe(false)
  })

  it('saves only the settings that changed', async () => {
    const patchBodies = fakeSettingsApi()
    const user = userEvent.setup({ delay: null })
    renderWithQuery(<PreferencesCard />)

    await pick(user, 'Theme', 'Dark')
    await pick(user, 'Date format', 'YYYY-MM-DD (2026-12-31)')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(await screen.findByText('Settings saved.')).toBeTruthy()
    expect(patchBodies).toEqual([{ theme: 'dark', date_format: 'YYYY-MM-DD' }])
    // The new values are now the saved ones, so there is nothing left to save.
    expect(
      screen.getByRole('button', { name: 'Save' }).hasAttribute('disabled'),
    ).toBe(true)
  })

  it('can save a time zone', async () => {
    const patchBodies = fakeSettingsApi()
    const user = userEvent.setup({ delay: null })
    renderWithQuery(<PreferencesCard />)

    await pick(user, 'Time zone', 'Asia/Amman')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(await screen.findByText('Settings saved.')).toBeTruthy()
    expect(patchBodies).toEqual([{ time_zone: 'Asia/Amman' }])
  })

  it('does not send a setting that was changed and then changed back', async () => {
    const patchBodies = fakeSettingsApi()
    const user = userEvent.setup({ delay: null })
    renderWithQuery(<PreferencesCard />)

    await pick(user, 'Theme', 'Dark')
    await pick(user, 'Theme', 'Same as my device')

    expect(
      screen.getByRole('button', { name: 'Save' }).hasAttribute('disabled'),
    ).toBe(true)
    expect(patchBodies).toEqual([])
  })

  it('shows an error and keeps the choices when saving fails', async () => {
    fakeSettingsApi()
    server.use(
      http.patch('/api/v1/users/me/settings', () =>
        HttpResponse.json(
          {
            error: {
              code: 'validation_error',
              message: 'Invalid input.',
              details: null,
              request_id: 'req-1',
            },
          },
          { status: 422 },
        ),
      ),
    )
    const user = userEvent.setup({ delay: null })
    renderWithQuery(<PreferencesCard />)

    await pick(user, 'Theme', 'Dark')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(
      await screen.findByText('Please check the form', { exact: false }),
    ).toBeTruthy()
    // The user can fix it and try again: the choice is still there.
    expect(
      screen.getByRole('combobox', { name: 'Theme' }).textContent,
    ).toContain('Dark')
    expect(
      screen.getByRole('button', { name: 'Save' }).hasAttribute('disabled'),
    ).toBe(false)
  })
})
