import { useEffect, useRef, useState } from 'react'
import type { Flight } from '../api/types'
import type { Conversation, Turn } from '../hooks/useConversation'
import { wallClock } from '../lib/format'
import { FlightCard } from './FlightCard'
import { PromptField } from './PromptField'
import { StatusLine } from './StatusLine'

const DEFAULT_HINTS = ['Something earlier', 'Only direct flights', 'Back Sunday evening', 'Make it Lisbon instead']

function UserBubble({ text }: { text: string }) {
  return (
    <div className="flex animate-rise justify-end">
      <div className="max-w-[80%] rounded-[20px] bg-white/8 px-4 py-2.5 text-[15px] leading-[1.4] text-ink-2">{text}</div>
    </div>
  )
}

function FlightList({ flights, current, busy, onBook }: { flights: Flight[]; current: boolean; busy: boolean; onBook: (f: Flight) => void }) {
  const [openId, setOpenId] = useState<string | null>(null)
  const expanded = current ? openId : null

  return (
    <div
      className={`flex flex-col gap-2.5 transition-[opacity,filter] duration-600 ${
        current ? '' : 'opacity-35 saturate-0 hover:opacity-70'
      }`}
    >
      {flights.map((flight, i) => (
        <FlightCard
          key={flight.id}
          flight={flight}
          index={i}
          open={expanded === flight.id}
          onToggle={() => setOpenId(expanded === flight.id ? null : flight.id)}
          onBook={() => onBook(flight)}
          bookDisabled={busy}
        />
      ))}
    </div>
  )
}

function RogerTurn({
  turn,
  current,
  busy,
  onBook,
  onRetry,
}: {
  turn: Extract<Turn, { role: 'roger' }>
  current: boolean
  busy: boolean
  onBook: (f: Flight) => void
  onRetry: () => void
}) {
  return (
    <div className="flex animate-rise flex-col gap-3.5 [animation-delay:250ms]">
      {turn.state === 'thinking' && <StatusLine />}
      {turn.state === 'failed' && (
        <p className="m-0 animate-rise text-[17px] leading-[1.45] text-ink-3">
          Roger couldn't be reached.{' '}
          <button type="button" onClick={onRetry} disabled={busy} className="cursor-pointer text-ink-2 underline decoration-white/30 underline-offset-4 hover:text-ink">
            Try again
          </button>
        </p>
      )}
      {turn.state === 'done' && (
        <>
          <p className="m-0 animate-rise text-[17px] leading-[1.45] whitespace-pre-line text-ink-2">{turn.text}</p>
          {turn.flights && turn.flights.length > 0 && (
            <FlightList flights={turn.flights} current={current} busy={busy} onBook={onBook} />
          )}
        </>
      )}
    </div>
  )
}

interface ChatViewProps {
  conversation: Conversation
  onStartOver: () => void
}

/** The conversation with Roger: transcript, flight options and the input dock. */
export function ChatView({ conversation, onStartOver }: ChatViewProps) {
  const { turns, busy, suggestions, send, retry } = conversation
  const thread = useRef<HTMLDivElement>(null)

  // Only the most recent set of flights stays interactive; older ones fade back
  const latestFlightsTurn = turns.findLast((t) => t.role === 'roger' && (t.flights?.length ?? 0) > 0)?.id

  useEffect(() => {
    const node = thread.current
    if (!node) return
    const timer = setTimeout(() => node.scrollTo({ top: node.scrollHeight, behavior: 'smooth' }), 200)
    return () => clearTimeout(timer)
  }, [turns])

  function book(flight: Flight) {
    const { time, period } = wallClock(flight.departure)
    send(`Book ${flight.flightNumber} at ${time}${period}`, { type: 'select_flight', flightId: flight.id })
  }

  return (
    <>
      <div ref={thread} className="scrollbar-none absolute inset-0 overflow-y-auto">
        <div
          aria-live="polite"
          className="mx-auto flex w-full max-w-115 flex-col gap-5.5 px-4 pt-[calc(84px+env(safe-area-inset-top))] pb-[calc(140px+env(safe-area-inset-bottom))]"
        >
          {turns.map((turn) =>
            turn.role === 'user' ? (
              <UserBubble key={turn.id} text={turn.text} />
            ) : (
              <RogerTurn
                key={turn.id}
                turn={turn}
                current={turn.id === latestFlightsTurn}
                busy={busy}
                onBook={book}
                onRetry={() => retry(turn.id)}
              />
            ),
          )}
        </div>
      </div>

      <header className="pointer-events-none absolute inset-x-0 top-0 z-10 flex justify-center bg-linear-to-b from-black from-45% to-transparent px-4 pt-[calc(18px+env(safe-area-inset-top))] pb-7">
        <button
          type="button"
          onClick={onStartOver}
          title="Start over"
          className="pointer-events-auto cursor-pointer px-2.5 py-1.5 text-[15px] font-semibold text-ink-4 transition-colors duration-300 hover:text-ink-2"
        >
          Where to?
        </button>
      </header>

      <div
        className={`absolute inset-x-0 bottom-0 flex justify-center bg-linear-to-b from-transparent to-black to-45% px-4 pt-10 pb-[calc(20px+env(safe-area-inset-bottom))] transition-[opacity,filter,translate] duration-600 ease-soft ${
          busy ? 'pointer-events-none translate-y-2.5 opacity-0 blur-[10px]' : ''
        }`}
      >
        <PromptField
          label="Reply to Roger"
          hints={suggestions.length > 0 ? suggestions : DEFAULT_HINTS}
          onSubmit={(text) => send(text)}
          disabled={busy}
          className="max-w-115"
        />
      </div>
    </>
  )
}
