// @vitest-environment jsdom
import { act, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { endSession, startSession } from '@/lib/session-store'
import { renderWithQuery } from '@/test/render'
import { resetSession } from '@/test/session'
import { server, startFakeApi } from '@/test/server'

import { PreferencesCard } from './PreferencesCard'
import { ThemeSync } from './ThemeSync'
import type { Settings } from './settings-options'

startFakeApi()

const SETTINGS: Settings = {
  theme: 'light',
  time_zone: 'UTC',
  date_format: 'DD/MM/YYYY',
  dashboard_sort: 'last_activity',
}

const isDark = () => document.documentElement.classList.contains('dark')

// jsdom has no matchMedia, and "system" asks for it. Say the device is in light mode.
beforeEach(() => {
  resetSession()
  window.matchMedia = ((query: string) => ({
    matches: false,
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  })) as unknown as typeof window.matchMedia
})

afterEach(() => {
  document.documentElement.classList.remove('dark')
})

describe('ThemeSync', () => {
  it('turns on dark mode when the saved theme is dark', async () => {
    startSession('token-123')
    server.use(
      http.get('/api/v1/users/me/settings', () =>
        HttpResponse.json({ ...SETTINGS, theme: 'dark' }),
      ),
    )
    renderWithQuery(<ThemeSync />)

    await expect.poll(isDark).toBe(true)
  })

  it('stays light when the saved theme is light', async () => {
    startSession('token-123')
    server.use(
      http.get('/api/v1/users/me/settings', () => HttpResponse.json(SETTINGS)),
    )
    renderWithQuery(<ThemeSync />)

    // Give the settings time to arrive, then check nothing turned dark.
    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(isDark()).toBe(false)
  })

  it('does not ask for settings when nobody is logged in', async () => {
    // No handler is set: a request would fail the test (unhandled request).
    endSession()
    renderWithQuery(<ThemeSync />)

    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(isDark()).toBe(false)
  })

  it('goes back to the device theme when the user logs out', async () => {
    startSession('token-123')
    server.use(
      http.get('/api/v1/users/me/settings', () =>
        HttpResponse.json({ ...SETTINGS, theme: 'dark' }),
      ),
    )
    renderWithQuery(<ThemeSync />)
    await expect.poll(isDark).toBe(true)

    act(() => endSession())

    await expect.poll(isDark).toBe(false)
  })

  it('applies a new theme as soon as it is saved, without a reload', async () => {
    startSession('token-123')
    let current = SETTINGS
    server.use(
      http.get('/api/v1/users/me/settings', () => HttpResponse.json(current)),
      http.patch('/api/v1/users/me/settings', async ({ request }) => {
        current = {
          ...current,
          ...((await request.json()) as Partial<Settings>),
        }
        return HttpResponse.json(current)
      }),
    )
    const user = userEvent.setup({ delay: null })
    renderWithQuery(
      <>
        <ThemeSync />
        <PreferencesCard />
      </>,
    )

    await user.click(await screen.findByRole('combobox', { name: 'Theme' }))
    await user.click(await screen.findByRole('option', { name: 'Dark' }))
    // Choosing is not saving: the page is still light.
    expect(isDark()).toBe(false)

    await user.click(screen.getByRole('button', { name: 'Save' }))

    await expect.poll(isDark).toBe(true)
  })
})
