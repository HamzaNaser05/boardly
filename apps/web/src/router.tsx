// The addresses (URLs) of the app and the page each one shows.
import { createBrowserRouter, Navigate } from 'react-router'

import { AppLayout } from '@/components/AppLayout'
import { NotFoundPage } from '@/components/NotFoundPage'
import { ActivityPage } from '@/features/admin/ActivityPage'
import { AdminHome, AdminLayout } from '@/features/admin/AdminLayout'
import { BoardsAdminPage } from '@/features/admin/BoardsAdminPage'
import { GroupsPage } from '@/features/admin/GroupsPage'
import { RequirePermission } from '@/features/admin/RequirePermission'
import { UsersPage } from '@/features/admin/UsersPage'
import { LoginPage } from '@/features/auth/LoginPage'
import { PublicOnly, RequireAuth } from '@/features/auth/RouteGuards'
import { SignUpPage } from '@/features/auth/SignUpPage'
import { VerifyEmailPage } from '@/features/auth/VerifyEmailPage'
import { BoardPage } from '@/features/board-view/BoardPage'
import { CardWindow } from '@/features/board-view/CardWindow'
import { BoardsPage } from '@/features/boards/BoardsPage'
import { AcceptInvitationPage } from '@/features/members/AcceptInvitationPage'
import { SettingsPage } from '@/features/settings/SettingsPage'

export const router = createBrowserRouter([
  { path: '/', element: <Navigate to="/boards" replace /> },
  {
    // Log-in and sign-up: for people who are not logged in.
    element: <PublicOnly />,
    children: [
      { path: '/login', element: <LoginPage /> },
      { path: '/sign-up', element: <SignUpPage /> },
    ],
  },
  // The links in the emails open here, logged in or not.
  { path: '/verify-email', element: <VerifyEmailPage /> },
  { path: '/accept-invitation', element: <AcceptInvitationPage /> },
  {
    // Every page inside needs a logged-in user, and gets the header.
    element: <RequireAuth />,
    children: [
      {
        element: <AppLayout />,
        children: [
          { path: '/boards', element: <BoardsPage /> },
          {
            path: '/boards/:boardId',
            element: <BoardPage />,
            // Opens on top of the board, which stays on the page behind it.
            children: [{ path: 'cards/:cardId', element: <CardWindow /> }],
          },
          { path: '/settings', element: <SettingsPage /> },
          { path: '/admin', element: <AdminHome /> },
          {
            // A new admin page also needs a line in admin-pages.ts.
            element: <AdminLayout />,
            children: [
              {
                element: <RequirePermission permission="user.view" />,
                children: [{ path: '/admin/users', element: <UsersPage /> }],
              },
              {
                element: <RequirePermission permission="group.view" />,
                children: [{ path: '/admin/groups', element: <GroupsPage /> }],
              },
              {
                element: <RequirePermission permission="board.view" />,
                children: [
                  { path: '/admin/boards', element: <BoardsAdminPage /> },
                ],
              },
              {
                element: <RequirePermission permission="activity.read" />,
                children: [
                  { path: '/admin/activity', element: <ActivityPage /> },
                ],
              },
            ],
          },
        ],
      },
    ],
  },
  // Any other address.
  { path: '*', element: <NotFoundPage /> },
])
