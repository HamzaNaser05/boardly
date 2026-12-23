// The frame of the admin pages: a menu to go from one to the other, above the page.
import { useEffect, useRef } from 'react'
import { Navigate, NavLink, Outlet, useLocation } from 'react-router'

import { LoadingPlaceholder } from '@/components/LoadingPlaceholder'
import { useCurrentUser } from '@/features/auth/useCurrentUser'
import { cn } from '@/lib/utils'

import { ADMIN_PAGES, adminPagesFor } from './admin-pages'

export function AdminLayout() {
  const { data: user } = useCurrentUser()
  const pages = user ? adminPagesFor(user.permissions) : []

  // On a phone the menu is wider than the screen: show the name of the open page.
  const { pathname } = useLocation()
  const menuRef = useRef<HTMLUListElement>(null)
  useEffect(() => {
    menuRef.current
      ?.querySelector('[aria-current="page"]')
      ?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }, [pathname, pages.length])

  return (
    <>
      {pages.length > 0 && (
        <nav
          aria-label="Admin pages"
          className="mx-auto w-full max-w-4xl px-6 pt-6"
        >
          {/* No scrollbar: it would cover the line under the open page. The menu still scrolls
              with a finger, and the name that is cut off shows that there is more. */}
          <ul
            ref={menuRef}
            className="flex gap-4 [scrollbar-width:none] overflow-x-auto border-b pt-1 sm:gap-6"
          >
            {pages.map((page) => (
              <li key={page.path}>
                {/* NavLink also tells screen readers which page is open (aria-current). */}
                <NavLink
                  to={page.path}
                  className={({ isActive }) =>
                    cn(
                      'flex items-center gap-2 whitespace-nowrap rounded-t-md border-b-2 px-1 py-2 font-semibold outline-none focus-visible:ring-3 focus-visible:ring-ring/50',
                      isActive
                        ? 'border-primary text-foreground'
                        : 'border-transparent text-muted-foreground hover:text-foreground',
                    )
                  }
                >
                  <page.Icon aria-hidden className="size-4" />
                  {page.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      )}
      <Outlet />
    </>
  )
}

// The address /admin: goes to the first page that the user may open.
export function AdminHome() {
  const { data: user, isPending } = useCurrentUser()
  if (isPending) return <LoadingPlaceholder>{null}</LoadingPlaceholder>

  // Without any admin page (or without the user), the first page says what is wrong.
  const [page = ADMIN_PAGES[0]] = adminPagesFor(user?.permissions ?? [])
  return <Navigate to={page.path} replace />
}
