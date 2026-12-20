import { beforeEach, describe, expect, it } from 'vitest'

import { queryClient } from '@/lib/query-client'
import { endSession, startSession } from '@/lib/session-store'

beforeEach(() => {
  queryClient.clear()
  endSession()
})

describe('queryClient', () => {
  it("forgets the user's data when the session ends", () => {
    startSession('token')
    queryClient.setQueryData(['current-user'], { display_name: 'Hamza' })

    endSession()

    expect(queryClient.getQueryData(['current-user'])).toBeUndefined()
  })

  it('keeps the data while the user stays logged in (a token renewal)', () => {
    startSession('old')
    queryClient.setQueryData(['current-user'], { display_name: 'Hamza' })

    startSession('new')

    expect(queryClient.getQueryData(['current-user'])).toEqual({
      display_name: 'Hamza',
    })
  })
})
