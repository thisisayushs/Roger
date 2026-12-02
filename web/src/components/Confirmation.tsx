import type { ReactNode } from 'react'
import type { Booking } from '../api/types'
import { localDay } from '../lib/format'
import { FlightTimes } from './FlightTimes'

interface ConfirmationProps {
  booking: Booking
  onBack: () => void
  onPlanAnother: () => void
}

function GhostButton({ onClick, children }: { onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="cursor-pointer px-3 py-2 text-[15px] text-ink-3 transition-colors duration-300 hover:text-ink"
    >
      {children}
    </button>
  )
}

const stagger = (i: number) => ({ animationDelay: `${450 + i * 120}ms` })

/** Shown once Roger has booked or held a flight. */
export function Confirmation({ booking, onBack, onPlanAnother }: ConfirmationProps) {
  const { flight, seat, status, reference } = booking
  const details = [`${flight.airline} ${flight.flightNumber}`, localDay(flight.departure), seat].filter(Boolean).join(' · ')

  return (
    <div className="flex h-full items-center justify-center px-4">
      {/* Keyed so the entrance plays again for each new booking */}
      <div key={reference} className="flex flex-col items-center text-center">
        <p className="m-0 animate-rise text-[13px] tracking-[0.06em] text-ink-4" style={stagger(0)}>
          {status === 'held' ? 'Held for 24 hours' : 'Booked'} · {reference}
        </p>
        <h2 className="mt-3.5 mb-0 animate-rise text-[30px] font-semibold tracking-[-0.01em]" style={stagger(1)}>
          You're going to {flight.destination.city}.
        </h2>
        <p className="mt-2.5 mb-0 animate-rise text-[15px] text-ink-3" style={stagger(2)}>
          {details}
        </p>
        <div className="mt-8.5 w-full max-w-90 animate-rise rounded-[22px] bg-card px-6 py-4.5 hairline" style={stagger(3)}>
          <FlightTimes flight={flight} />
        </div>
        <div className="mt-7.5 flex animate-rise gap-1.5" style={stagger(4)}>
          <GhostButton onClick={onBack}>Back to Roger</GhostButton>
          <GhostButton onClick={onPlanAnother}>Plan another trip</GhostButton>
        </div>
      </div>
    </div>
  )
}
