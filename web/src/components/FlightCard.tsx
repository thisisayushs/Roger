import { useEffect, useId, useRef } from 'react'
import type { Flight } from '../api/types'
import { duration, money } from '../lib/format'
import { FlightTimes } from './FlightTimes'

interface FlightCardProps {
  flight: Flight
  open: boolean
  onToggle: () => void
  onBook: () => void
  bookDisabled: boolean
  /** Position in the list, used to stagger the entrance. */
  index: number
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-[11px] tracking-[0.07em] text-ink-4 uppercase">{label}</dt>
      <dd className="text-sm font-medium text-ink-2">{value}</dd>
    </div>
  )
}

/** A flight option. Tap to reveal the details and book it. */
export function FlightCard({ flight, open, onToggle, onBook, bookDisabled, index }: FlightCardProps) {
  const detailsId = useId()
  const card = useRef<HTMLDivElement>(null)
  const stop = flight.layovers[0]

  useEffect(() => {
    if (!open) return
    const timer = setTimeout(() => card.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }), 250)
    return () => clearTimeout(timer)
  }, [open])

  return (
    <div
      ref={card}
      style={{ animationDelay: `${120 + index * 110}ms` }}
      className={`animate-rise rounded-[22px] transition-[background-color,box-shadow] duration-300 ${
        open ? 'bg-white/6 hairline-lit' : 'bg-card hairline hover:bg-white/5'
      }`}
    >
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        aria-controls={detailsId}
        className="block w-full cursor-pointer rounded-[22px] px-5 pt-4.5 pb-4.5 text-left outline-none focus-visible:ring-1 focus-visible:ring-white/30"
      >
        <FlightTimes flight={flight} />
        <div className="mt-3.5 text-[13px] text-ink-3">
          {flight.airline} · {flight.flightNumber}
        </div>
        {flight.highlight && <div className="mt-0.75 text-sm text-ink-2">{flight.highlight}</div>}
      </button>

      <div
        id={detailsId}
        inert={!open}
        className={`grid transition-[grid-template-rows] duration-500 ease-soft ${open ? 'grid-rows-[1fr]' : 'grid-rows-[0fr]'}`}
      >
        <div className="overflow-hidden">
          <div
            className={`px-5 pb-4.5 transition-[opacity,filter] duration-400 ${
              open ? 'opacity-100 delay-120' : 'blur-out'
            }`}
          >
            <dl className="grid grid-cols-2 gap-x-4 gap-y-3 border-t border-line pt-4">
              <Fact label="Cabin" value={flight.cabin} />
              <Fact label="Aircraft" value={flight.aircraft} />
              {flight.baggage && <Fact label="Bags" value={flight.baggage} />}
              {stop ? (
                <Fact label="Stop" value={`${duration(stop.minutes)} in ${stop.airport.city}`} />
              ) : flight.amenities && flight.amenities.length > 0 ? (
                <Fact label="On board" value={flight.amenities.join(', ')} />
              ) : null}
            </dl>
            <div className="mt-4.5 flex items-center justify-between">
              <span className="text-[13px] text-ink-4">{money(flight.fare)} round trip</span>
              <button
                type="button"
                onClick={onBook}
                disabled={bookDisabled}
                className="cursor-pointer rounded-full bg-white px-5 py-2.75 text-[15px] font-semibold text-black transition-[opacity,scale] duration-150 hover:opacity-90 active:scale-96 disabled:cursor-default disabled:opacity-40"
              >
                Book this flight
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
