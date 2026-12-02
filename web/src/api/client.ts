import { createHttpClient } from './httpClient'
import { createMockClient } from './mockClient'
import type { RogerClient } from './types'

/**
 * Picks the client once at startup. Set `VITE_API_BASE_URL` (e.g. in `.env.local`)
 * to talk to the real dialogue system; leave it unset to use the in-browser mock.
 */
function createClient(): RogerClient {
  const baseUrl = import.meta.env.VITE_API_BASE_URL?.trim()
  return baseUrl ? createHttpClient(baseUrl) : createMockClient()
}

export const roger: RogerClient = createClient()

export type * from './types'
