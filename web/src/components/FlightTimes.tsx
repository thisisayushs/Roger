import type { Flight } from '../api/types'
import { daysBetween, duration, wallClock } from '../lib/format'

function Clock({ iso, code, align, dayOffset = 0 }: { iso: string; code: string; align: 'start' | 'end'; dayOffset?: number }) {
  const { time, period } = wallClock(iso)
  return (
    <div className={`flex-none ${align === 'end' ? 'text-right' : 'text-left'}`}>
      <span className="text-2xl font-semibold tracking-[-0.01em]">{time}</span>
      <span className="ml-0.5 text-[13px] text-ink-3">{period}</span>
      {dayOffset > 0 && (
        <span className="ml-0.75 align-[6px] text-[11px] text-ink-4" title={`Arrives ${dayOffset} day${dayOffset > 1 ? 's' : ''} later`}>
          +{dayOffset}
        </span>
      )}
      <span className="mt-0.5 block text-xs tracking-[0.08em] text-ink-4">{code}</span>
    </div>
  )
}

/** Departure → arrival at a glance: local times, duration and stops. */
export function FlightTimes({ flight, className = '' }: { flight: Flight; className?: string }) {
  const stop = flight.layovers[0]
  return (
    <div className={`flex items-center gap-3.5 ${className}`}>
      <Clock iso={flight.departure} code={flight.origin.code} align="start" />
      <div className="flex flex-1 flex-col items-center gap-1.75 text-xs whitespace-nowrap text-ink-4">
        <span>{duration(flight.durationMinutes)}</span>
        <i className="relative block h-px w-full bg-linear-to-r from-transparent via-white/25 to-transparent">
          {stop && <span className="absolute -top-0.5 left-1/2 size-1.25 -translate-x-1/2 rounded-full bg-white/55" />}
        </i>
        <span>{stop ? flight.layovers.map((l) => l.airport.code).join(', ') : 'Direct'}</span>
      </div>
      <Clock
        iso={flight.arrival}
        code={flight.destination.code}
        align="end"
        dayOffset={daysBetween(flight.departure, flight.arrival)}
      />
    </div>
  )
}
