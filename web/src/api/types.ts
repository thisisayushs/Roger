/**
 * The contract between the web UI and Roger's dialogue system.
 *
 * The UI only ever talks to a `RogerClient`. The Python backend implements the
 * same shapes over HTTP (see `httpClient.ts` and the README), and `mockClient.ts`
 * implements them in the browser so the UI can be developed on its own.
 */

export interface Airport {
  /** IATA code, e.g. "ZRH". */
  code: string
  city: string
}

export interface Layover {
  airport: Airport
  minutes: number
}

export interface Money {
  amount: number
  /** ISO 4217 code, e.g. "EUR". */
  currency: string
}

export interface Flight {
  id: string
  airline: string
  /** e.g. "LX 39". */
  flightNumber: string
  aircraft: string
  origin: Airport
  destination: Airport
  /**
   * Local wall-clock times at each airport, ISO 8601 with offset,
   * e.g. "2026-12-05T13:55:00-08:00". The UI shows the clock time as written.
   */
  departure: string
  arrival: string
  durationMinutes: number
  /** Empty for a direct flight. */
  layovers: Layover[]
  fare: Money
  cabin: string
  baggage?: string
  amenities?: string[]
  /** One short line on why Roger picked it, e.g. "Lands 8:10am, the whole day ahead". */
  highlight?: string
}

export interface Booking {
  /** Booking reference, e.g. "R7KQ2M". */
  reference: string
  status: 'held' | 'confirmed'
  flight: Flight
  /** e.g. "Window, 31A". Seat selection happens in the dialogue. */
  seat?: string
}

/** Something the user did in the UI instead of typing, sent along with a message. */
export type UserAction = { type: 'select_flight'; flightId: string }

export interface ChatRequest {
  /** Omitted on the first turn; the server starts a new dialogue and returns one. */
  sessionId?: string
  message: string
  action?: UserAction
}

export interface ChatResponse {
  sessionId: string
  /** Roger's reply, as plain text. */
  reply: string
  /** Flights to show under the reply, best first. */
  flights?: Flight[]
  /** Set once a booking has been made or held. */
  booking?: Booking
  /** Short things the user might say next, shown as hints in the input. */
  suggestions?: string[]
}

export interface RogerClient {
  send(request: ChatRequest, signal?: AbortSignal): Promise<ChatResponse>
}
