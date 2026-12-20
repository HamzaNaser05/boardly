// The addresses (URLs) of the app and the page each one shows.
import { createBrowserRouter, Navigate } from 'react-router'

import { NotFoundPage } from '@/components/NotFoundPage'
import { LoginPage } from '@/features/auth/LoginPage'
import { SignUpPage } from '@/features/auth/SignUpPage'
import { VerifyEmailPage } from '@/features/auth/VerifyEmailPage'
import { BoardsPage } from '@/features/boards/BoardsPage'

export const router = createBrowserRouter([
  { path: '/', element: <Navigate to="/boards" replace /> },
  { path: '/login', element: <LoginPage /> },
  { path: '/sign-up', element: <SignUpPage /> },
  { path: '/verify-email', element: <VerifyEmailPage /> },
  { path: '/boards', element: <BoardsPage /> },
  // Any other address.
  { path: '*', element: <NotFoundPage /> },
])
