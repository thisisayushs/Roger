import { useCallback, useEffect, useRef, useState } from 'react'
import type { Booking, ChatRequest, Flight, RogerClient, UserAction } from '../api/types'

export type Turn =
  | { id: string; role: 'user'; text: string }
  | {
      id: string
      role: 'roger'
      state: 'thinking' | 'done' | 'failed'
      text?: string
      flights?: Flight[]
      /** Kept so a failed turn can be sent again as it was. */
      request: Omit<ChatRequest, 'sessionId'>
    }

export interface Conversation {
  turns: Turn[]
  busy: boolean
  suggestions: string[]
  /** The latest booking Roger made, until the conversation is reset. */
  booking: Booking | undefined
  send: (message: string, action?: UserAction) => void
  retry: (turnId: string) => void
  reset: () => void
}

const newId = () => crypto.randomUUID()

/** Owns one dialogue with Roger: the transcript, the session id and the request in flight. */
export function useConversation(client: RogerClient): Conversation {
  const [turns, setTurns] = useState<Turn[]>([])
  const [suggestions, setSuggestions] = useState<string[]>([])
  const [booking, setBooking] = useState<Booking>()
  const sessionId = useRef<string | undefined>(undefined)
  const inFlight = useRef<AbortController | null>(null)

  const busy = turns.some((t) => t.role === 'roger' && t.state === 'thinking')

  const request = useCallback(
    async (turnId: string, body: Omit<ChatRequest, 'sessionId'>) => {
      const controller = new AbortController()
      inFlight.current = controller
      try {
        const response = await client.send({ ...body, sessionId: sessionId.current }, controller.signal)
        sessionId.current = response.sessionId
        setTurns((all) =>
          all.map((t) =>
            t.id === turnId ? { ...t, state: 'done', text: response.reply, flights: response.flights } : t,
          ),
        )
        setSuggestions(response.suggestions ?? [])
        if (response.booking) setBooking(response.booking)
      } catch (error) {
        if (controller.signal.aborted) return
        console.error('Roger request failed', error)
        setTurns((all) => all.map((t) => (t.id === turnId ? { ...t, state: 'failed' } : t)))
      } finally {
        if (inFlight.current === controller) inFlight.current = null
      }
    },
    [client],
  )

  const send = useCallback(
    (message: string, action?: UserAction) => {
      const text = message.trim()
      if (!text || inFlight.current) return
      const body = { message: text, action }
      const rogerTurn: Turn = { id: newId(), role: 'roger', state: 'thinking', request: body }
      setTurns((all) => [...all, { id: newId(), role: 'user', text }, rogerTurn])
      void request(rogerTurn.id, body)
    },
    [request],
  )

  const retry = useCallback(
    (turnId: string) => {
      const turn = turns.find((t) => t.id === turnId)
      if (!turn || turn.role !== 'roger' || turn.state !== 'failed' || inFlight.current) return
      setTurns((all) => all.map((t) => (t.id === turnId ? { ...t, state: 'thinking' } : t)))
      void request(turnId, turn.request)
    },
    [request, turns],
  )

  const reset = useCallback(() => {
    inFlight.current?.abort()
    inFlight.current = null
    sessionId.current = undefined
    setTurns([])
    setSuggestions([])
    setBooking(undefined)
  }, [])

  useEffect(() => () => inFlight.current?.abort(), [])

  return { turns, busy, suggestions, booking, send, retry, reset }
}
