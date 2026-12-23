// The frame around the sign-up and log-in forms: a blue panel with the brand on the left
// (hidden on narrow screens) and the form on the right. It matches the approved mockup.
import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { BrandMark } from '@/components/BrandMark'
import { usePageTitle } from '@/hooks/usePageTitle'
import { cn } from '@/lib/utils'

import { useReturnTo, type ReturnState } from './return-to'

const TABS = [
  { to: '/login', label: 'Log in' },
  { to: '/sign-up', label: 'Sign up' },
]

export function AuthLayout({
  active,
  title,
  subtitle,
  children,
}: {
  // Which tab is selected: the address of the current page.
  active: '/login' | '/sign-up'
  title: string
  subtitle: string
  children: ReactNode
}) {
  usePageTitle(TABS.find((tab) => tab.to === active)?.label)
  // Passed on when the user changes tabs, so `returnTo` is not lost (return-to.ts).
  const state: ReturnState = { returnTo: useReturnTo() }

  return (
    <div className="flex min-h-screen">
      <section className="hidden flex-1 flex-col gap-12 bg-primary p-14 text-primary-foreground md:flex">
        <div className="flex items-center gap-2.5 text-2xl font-bold">
          <BrandMark className="bg-primary-foreground text-primary" />
          Boardly
        </div>
        <div className="space-y-4">
          <h2 className="max-w-md text-4xl leading-tight font-bold tracking-tight">
            Plan together, in real time.
          </h2>
          <p className="max-w-md text-lg text-primary-foreground/85">
            Boards, lists and cards that update for everyone the moment
            something changes.
          </p>
        </div>
      </section>

      <main className="flex flex-1 items-center justify-center px-6 py-12">
        <div className="w-full max-w-sm">
          <nav aria-label="Account" className="mb-7 flex gap-2">
            {TABS.map((tab) => (
              <Link
                key={tab.to}
                to={tab.to}
                state={state}
                aria-current={tab.to === active ? 'page' : undefined}
                className={cn(
                  'rounded-md px-4 py-2 text-sm font-semibold text-muted-foreground hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none',
                  tab.to === active && 'bg-accent text-accent-foreground',
                )}
              >
                {tab.label}
              </Link>
            ))}
          </nav>
          <h1 className="text-3xl font-bold tracking-tight">{title}</h1>
          <p className="mt-1.5 mb-6 text-muted-foreground">{subtitle}</p>
          {children}
        </div>
      </main>
    </div>
  )
}
