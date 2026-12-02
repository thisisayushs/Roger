/**
 * An in-browser stand-in for Roger's dialogue system, so the UI can be built and
 * demoed without the model running. It follows the same contract as the real API
 * and fakes a small slot-filling dialogue: destination, then a flight, then a
 * seat, then an explicit confirmation before anything is booked.
 *
 * Everything here is placeholder data and keyword matching. It is not the
 * dialogue system and should never grow into one.
 */
import { duration, localDay, money } from '../lib/format'
import type { Airport, ChatRequest, ChatResponse, Flight, RogerClient } from './types'

const ORIGIN: Airport = { code: 'SFO', city: 'San Francisco' }
/** Hours from UTC at the origin (Pacific time in winter). */
const ORIGIN_UTC_OFFSET = -8

interface Carrier {
  airline: string
  flightNumber: string
  aircraft: string
}

interface Destination {
  airport: Airport
  /** Departure, in minutes after local midnight. */
  departs: number
  durationMinutes: number
  /** Hours ahead of the origin. */
  hoursAhead: number
  fare: number
  carriers: [Carrier, Carrier]
  hub: { airport: Airport; carrier: Carrier }
}

const ZURICH_HUB = {
  airport: { code: 'ZRH', city: 'Zurich' },
  carrier: { airline: 'Swiss', flightNumber: 'LX 39', aircraft: 'Airbus A340' },
}
const VANCOUVER_HUB = {
  airport: { code: 'YVR', city: 'Vancouver' },
  carrier: { airline: 'Air Canada', flightNumber: 'AC 8', aircraft: 'Boeing 787' },
}

const DESTINATIONS = {
  london: {
    airport: { code: 'LHR', city: 'London' }, departs: 835, durationMinutes: 620, hoursAhead: 8, fare: 1180,
    carriers: [
      { airline: 'British Airways', flightNumber: 'BA 286', aircraft: 'Boeing 777' },
      { airline: 'Virgin Atlantic', flightNumber: 'VS 20', aircraft: 'Airbus A350' },
    ],
    hub: ZURICH_HUB,
  },
  tokyo: {
    airport: { code: 'HND', city: 'Tokyo' }, departs: 660, durationMinutes: 665, hoursAhead: 17, fare: 1420,
    carriers: [
      { airline: 'ANA', flightNumber: 'NH 7', aircraft: 'Boeing 787' },
      { airline: 'Japan Airlines', flightNumber: 'JL 1', aircraft: 'Boeing 777' },
    ],
    hub: VANCOUVER_HUB,
  },
  rome: {
    airport: { code: 'FCO', city: 'Rome' }, departs: 860, durationMinutes: 700, hoursAhead: 9, fare: 1090,
    carriers: [
      { airline: 'ITA Airways', flightNumber: 'AZ 619', aircraft: 'Airbus A350' },
      { airline: 'United', flightNumber: 'UA 506', aircraft: 'Boeing 787' },
    ],
    hub: ZURICH_HUB,
  },
  singapore: {
    airport: { code: 'SIN', city: 'Singapore' }, departs: 540, durationMinutes: 995, hoursAhead: 16, fare: 1560,
    carriers: [
      { airline: 'Singapore Airlines', flightNumber: 'SQ 31', aircraft: 'Airbus A350' },
      { airline: 'United', flightNumber: 'UA 1', aircraft: 'Boeing 787' },
    ],
    hub: ZURICH_HUB,
  },
  lisbon: {
    airport: { code: 'LIS', city: 'Lisbon' }, departs: 810, durationMinutes: 660, hoursAhead: 8, fare: 980,
    carriers: [
      { airline: 'TAP Air Portugal', flightNumber: 'TP 238', aircraft: 'Airbus A330neo' },
      { airline: 'United', flightNumber: 'UA 64', aircraft: 'Boeing 767' },
    ],
    hub: ZURICH_HUB,
  },
  paris: {
    airport: { code: 'CDG', city: 'Paris' }, departs: 870, durationMinutes: 650, hoursAhead: 9, fare: 1140,
    carriers: [
      { airline: 'Air France', flightNumber: 'AF 83', aircraft: 'Boeing 777' },
      { airline: 'United', flightNumber: 'UA 990', aircraft: 'Boeing 787' },
    ],
    hub: ZURICH_HUB,
  },
  seoul: {
    airport: { code: 'ICN', city: 'Seoul' }, departs: 680, durationMinutes: 740, hoursAhead: 17, fare: 1310,
    carriers: [
      { airline: 'Korean Air', flightNumber: 'KE 24', aircraft: 'Boeing 747-8' },
      { airline: 'Asiana', flightNumber: 'OZ 211', aircraft: 'Airbus A350' },
    ],
    hub: VANCOUVER_HUB,
  },
  zurich: {
    airport: { code: 'ZRH', city: 'Zurich' }, departs: 900, durationMinutes: 665, hoursAhead: 9, fare: 1210,
    carriers: [
      { airline: 'Swiss', flightNumber: 'LX 39', aircraft: 'Airbus A340' },
      { airline: 'United', flightNumber: 'UA 52', aircraft: 'Boeing 767' },
    ],
    hub: {
      airport: { code: 'LHR', city: 'London' },
      carrier: { airline: 'British Airways', flightNumber: 'BA 286', aircraft: 'Boeing 777' },
    },
  },
} satisfies Record<string, Destination>

type DestinationKey = keyof typeof DESTINATIONS

const DESTINATION_WORDS: [RegExp, DestinationKey][] = [
  [/london|heathrow|lhr|gatwick/, 'london'],
  [/tokyo|haneda|narita|japan/, 'tokyo'],
  [/rome|italy|fco/, 'rome'],
  [/singapore/, 'singapore'],
  [/lisbon|portugal/, 'lisbon'],
  [/paris|france|cdg/, 'paris'],
  [/seoul|korea|incheon/, 'seoul'],
]

const SEATS = {
  window: { label: 'Window, 31A', spoken: 'window seat 31A' },
  aisle: { label: 'Aisle, 22C', spoken: 'aisle seat 22C' },
  any: { label: 'Window, 18K', spoken: 'window seat 18K' },
}

const SEARCH_SUGGESTIONS = ['Something earlier', 'Only direct flights', 'A short stop in Zurich', 'Make it Lisbon instead']

type Stage = 'search' | 'seat' | 'confirm' | 'jetlag'

interface Session {
  destination?: DestinationKey
  texts: string[]
  shown: Flight[]
  stage: Stage
  pending?: Flight
  seat?: string
}

/* ---------- Time helpers ---------- */

const pad = (n: number) => String(n).padStart(2, '0')

function offsetString(hours: number): string {
  const sign = hours < 0 ? '-' : '+'
  return `${sign}${pad(Math.abs(hours))}:00`
}

/** ISO 8601 local time with offset, `minutes` after midnight of `day` (may roll over). */
function localIso(day: Date, minutes: number, utcOffsetHours: number): string {
  const date = new Date(day)
  date.setDate(date.getDate() + Math.floor(minutes / 1440))
  const m = ((minutes % 1440) + 1440) % 1440
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(Math.floor(m / 60))}:${pad(m % 60)}:00${offsetString(utcOffsetHours)}`
  )
}

function nextWeekday(weekday: number): Date {
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const ahead = (weekday - today.getDay() + 7) % 7 || 7
  today.setDate(today.getDate() + ahead)
  return today
}

function clock(minutes: number): string {
  const m = ((minutes % 1440) + 1440) % 1440
  const h = Math.floor(m / 60)
  return `${h % 12 || 12}:${pad(m % 60)}${h < 12 ? 'am' : 'pm'}`
}

const formatDay = (day: Date) =>
  day.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })

/* ---------- Understanding (keyword matching, the mock's whole "NLU") ---------- */

function findDestination(text: string): DestinationKey | undefined {
  const t = text.toLowerCase()
  let found: DestinationKey | undefined
  for (const [pattern, key] of DESTINATION_WORDS) if (pattern.test(t)) found = key
  if (!found && /zurich/.test(t) && !/via|stop|layover|hours? in/.test(t)) found = 'zurich'
  return found
}

interface Preferences {
  direct: boolean
  layover: boolean
  morning: boolean
  noRedEye: boolean
  day: Date
}

function preferences(texts: string[]): Preferences {
  const all = texts.join(' ').toLowerCase()
  const last = (texts.at(-1) ?? '').toLowerCase()
  const saysDirect = (t: string) => /direct|non.?stop/.test(t)
  const saysStop = (t: string) => /layover|stop|via|hours? in|zurich/.test(t)
  return {
    direct: saysDirect(last) || (saysDirect(all) && !saysStop(last)),
    layover: saysStop(all) && !saysDirect(last),
    morning: /morning|land(ing)? early/.test(all),
    noRedEye: /red.?eye|overnight/.test(all),
    day: /friday/.test(all) ? nextWeekday(5) : nextWeekday(6),
  }
}

/* ---------- Flights ---------- */

function flightsFor(key: DestinationKey, prefs: Preferences): Flight[] {
  const d: Destination = DESTINATIONS[key]
  const options = [
    { carrier: d.carriers[0], departs: d.departs, duration: d.durationMinutes, fare: d.fare, layover: undefined },
    { carrier: d.carriers[1], departs: d.departs + 200, duration: d.durationMinutes + 10, fare: d.fare - 60, layover: undefined },
    { carrier: d.hub.carrier, departs: d.departs - 95, duration: d.durationMinutes + 170, fare: d.fare - 140, layover: 115 },
  ]

  let flights = options.map((o, i): Flight => {
    const arrivesAt = o.departs + o.duration + d.hoursAhead * 60
    const arrivalClock = clock(arrivesAt)
    const arrivalHour = (arrivesAt % 1440) / 60
    const highlight = o.layover
      ? `${duration(o.layover)} in ${d.hub.airport.city}, time to stretch`
      : i === 1
        ? `Leaves at ${clock(o.departs)}, no early alarm`
        : arrivalHour < 12
          ? `Lands ${arrivalClock}, the whole day ahead`
          : arrivalHour < 17
            ? `Lands ${arrivalClock}, in time to check in`
            : `Lands ${arrivalClock}, in time for dinner`

    return {
      id: `${key}-${i}`,
      airline: o.carrier.airline,
      flightNumber: o.carrier.flightNumber,
      aircraft: o.carrier.aircraft,
      origin: ORIGIN,
      destination: d.airport,
      departure: localIso(prefs.day, o.departs, ORIGIN_UTC_OFFSET),
      arrival: localIso(prefs.day, arrivesAt, ORIGIN_UTC_OFFSET + d.hoursAhead),
      durationMinutes: o.duration,
      layovers: o.layover ? [{ airport: d.hub.airport, minutes: o.layover }] : [],
      fare: { amount: o.fare, currency: 'USD' },
      cabin: 'Economy',
      baggage: '1 checked, 1 carry-on',
      amenities: ['Wi-Fi', 'Meals'],
      highlight,
    }
  })

  if (prefs.direct) flights = flights.filter((f) => f.layovers.length === 0)
  else if (prefs.layover) flights.sort((a, b) => b.layovers.length - a.layovers.length)
  return flights
}

function searchSummary(key: DestinationKey, flights: Flight[], prefs: Preferences, lead?: string): string {
  const d = DESTINATIONS[key]
  const count = flights.length === 3 ? 'Three' : 'Two'
  const parts = [lead ?? `${count} good ways to ${d.airport.city} on ${formatDay(prefs.day)}.`]
  const earliest = [...flights].sort((a, b) => Date.parse(a.arrival) - Date.parse(b.arrival))[0]
  if (prefs.morning && earliest) {
    const at = clock(Number(earliest.arrival.slice(11, 13)) * 60 + Number(earliest.arrival.slice(14, 16)))
    parts.push(Number(earliest.arrival.slice(11, 13)) < 12
      ? `The earliest lands at ${at}, so you get the morning.`
      : `Nothing gets you there before noon, ${at} is the earliest.`)
  }
  if (prefs.noRedEye) parts.push('All daytime departures, no red-eyes.')
  const stop = flights.find((f) => f.layovers.length > 0)?.layovers[0]
  if (prefs.layover && stop) parts.push(`The ${stop.airport.city} one gives you ${duration(stop.minutes)} on the ground.`)
  return parts.join(' ')
}

function refinementLead(text: string, switchedTo?: DestinationKey): string {
  const t = text.toLowerCase()
  if (switchedTo) return `Switching to ${DESTINATIONS[switchedTo].airport.city}.`
  if (/earl/.test(t)) return 'Earliest departures first.'
  if (/later|sleep in|late/.test(t)) return 'Later starts first.'
  if (/direct|non.?stop/.test(t)) return 'Just the direct ones.'
  if (/layover|stop|via|zurich/.test(t)) return 'Put the stopover up top.'
  return "Noted. Here's the updated set."
}

/* ---------- Dialogue ---------- */

function pickByWords(text: string, shown: Flight[]): Flight | undefined {
  const t = text.toLowerCase()
  if (!/book|take|hold|go with|pick/.test(t)) return undefined
  if (/cheapest/.test(t)) return [...shown].sort((a, b) => a.fare.amount - b.fare.amount)[0]
  const ordinal = ['first', 'second', 'third'].findIndex((w) => t.includes(w))
  if (ordinal >= 0) return shown[ordinal]
  return shown.find((f) => t.includes(f.flightNumber.toLowerCase()))
}

function askForSeat(session: Session, flight: Flight): Omit<ChatResponse, 'sessionId'> {
  session.pending = flight
  session.stage = 'seat'
  return {
    reply: `${flight.airline} ${flight.flightNumber}, good pick. Window or aisle?`,
    suggestions: ['Window', 'Aisle', 'Whatever is free'],
  }
}

function reference(): string {
  const letters = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
  return Array.from({ length: 6 }, () => letters[Math.floor(Math.random() * letters.length)]).join('')
}

function turn(session: Session, request: ChatRequest): Omit<ChatResponse, 'sessionId'> {
  const text = request.message.trim()
  const t = text.toLowerCase()

  if (request.action?.type === 'select_flight') {
    const flight = session.shown.find((f) => f.id === request.action?.flightId)
    if (flight) return askForSeat(session, flight)
  }

  if (session.stage === 'seat' && session.pending) {
    const seat = /window/.test(t) ? SEATS.window : /aisle/.test(t) ? SEATS.aisle : SEATS.any
    session.seat = seat.spoken
    session.stage = 'confirm'
    const f = session.pending
    return {
      reply: `${f.airline} ${f.flightNumber} on ${localDay(f.departure)}, ${seat.spoken}, ${money(f.fare)} round trip. Shall I book it?`,
      suggestions: ['Yes, book it', 'Not yet'],
    }
  }

  if (session.stage === 'confirm' && session.pending) {
    if (/^(y|yes|yeah|yep|sure|ok|okay|book|confirm|do it|please)/.test(t)) {
      // Roger confirms in the dialogue and takes the initiative with a follow-up
      const f = session.pending
      session.stage = 'jetlag'
      session.pending = undefined
      return {
        reply:
          `Done, you're booked on ${f.airline} ${f.flightNumber} to ${f.destination.city}, ` +
          `${session.seat ?? 'seat to be assigned'}. Your reference is ${reference()}.\n\n` +
          `${f.destination.city} is a big time change. Want me to plan your sleep for the days before you fly?`,
        suggestions: ['Yes, plan my sleep', 'No thanks'],
      }
    }
    session.stage = 'search'
    session.pending = undefined
    return { reply: "No problem, nothing's booked. The options are still above.", suggestions: SEARCH_SUGGESTIONS }
  }

  if (session.stage === 'jetlag') {
    session.stage = 'search'
    if (/^(y|yes|yeah|yep|sure|ok|okay|please|plan)/.test(t)) {
      return {
        reply: "Sleep planning isn't part of this mock yet. The real Roger will build it from your flight times.",
        suggestions: SEARCH_SUGGESTIONS,
      }
    }
    if (/^(n|no|nope|not now)/.test(t)) {
      return { reply: 'All set then. Anything else for this trip?', suggestions: SEARCH_SUGGESTIONS }
    }
  }

  const picked = pickByWords(text, session.shown)
  if (picked) return askForSeat(session, picked)

  session.texts.push(text)
  const found = findDestination(text)
  const isFirstSearch = session.shown.length === 0
  const switchedTo = found && session.destination && found !== session.destination ? found : undefined
  if (found) session.destination = found

  if (!session.destination) {
    return {
      reply: "Happy to help. Where would you like to fly?",
      suggestions: ['London this weekend', 'Tokyo, landing in the morning', 'Rome, no red-eyes'],
    }
  }

  const prefs = preferences(session.texts)
  const flights = flightsFor(session.destination, prefs)
  if (/earl/.test(t)) flights.sort((a, b) => a.departure.localeCompare(b.departure))
  if (/later|sleep in|late/.test(t)) flights.sort((a, b) => b.departure.localeCompare(a.departure))
  session.shown = flights

  const lead = isFirstSearch ? undefined : refinementLead(text, switchedTo)
  return { reply: searchSummary(session.destination, flights, prefs, lead), flights, suggestions: SEARCH_SUGGESTIONS }
}

function delay(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(resolve, ms)
    signal?.addEventListener('abort', () => {
      clearTimeout(timer)
      reject(signal.reason)
    }, { once: true })
  })
}

export function createMockClient(): RogerClient {
  const sessions = new Map<string, Session>()

  return {
    async send(request, signal) {
      // Feels like a model thinking, without making you wait for one
      await delay(900 + Math.random() * 900, signal)
      const sessionId = request.sessionId && sessions.has(request.sessionId) ? request.sessionId : crypto.randomUUID()
      let session = sessions.get(sessionId)
      if (!session) {
        session = { texts: [], shown: [], stage: 'search' }
        sessions.set(sessionId, session)
      }
      return { sessionId, ...turn(session, request) }
    },
  }
}
