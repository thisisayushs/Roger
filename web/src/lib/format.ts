import type { Money } from '../api/types'

/**
 * Wall-clock time as written in an ISO 8601 string, so a flight's times read
 * in each airport's local time whatever the viewer's time zone.
 */
export function wallClock(iso: string): { time: string; period: 'am' | 'pm' } {
  const hours = Number(iso.slice(11, 13))
  const minutes = iso.slice(14, 16)
  return { time: `${hours % 12 || 12}:${minutes}`, period: hours < 12 ? 'am' : 'pm' }
}

/** Calendar days between the local dates of two ISO strings ("+1" on arrival). */
export function daysBetween(fromIso: string, toIso: string): number {
  const day = (iso: string) => Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10))
  return Math.round((day(toIso) - day(fromIso)) / 86_400_000)
}

/** Local date of an ISO string, e.g. "Sat, Dec 5". */
export function localDay(iso: string): string {
  const date = new Date(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10))
  return date.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })
}

export function duration(minutes: number): string {
  return `${Math.floor(minutes / 60)}h ${String(minutes % 60).padStart(2, '0')}m`
}

export function money({ amount, currency }: Money): string {
  return new Intl.NumberFormat('en-US', { style: 'currency', currency, maximumFractionDigits: 0 }).format(amount)
}
