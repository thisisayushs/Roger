import type { ChatRequest, ChatResponse, RogerClient } from './types'

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

/** Talks to the dialogue system over HTTP: `POST {baseUrl}/chat`. */
export function createHttpClient(baseUrl: string): RogerClient {
  const root = baseUrl.replace(/\/+$/, '')

  return {
    async send(request: ChatRequest, signal?: AbortSignal): Promise<ChatResponse> {
      const response = await fetch(`${root}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(request),
        signal,
      })
      if (!response.ok) {
        throw new ApiError(response.status, `Roger answered ${response.status} ${response.statusText}`)
      }
      return (await response.json()) as ChatResponse
    },
  }
}
