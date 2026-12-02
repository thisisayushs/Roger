import { useEffect, useState } from 'react'

const SHOW_FOR = 5700
const FADE_FOR = 1200

/**
 * Cycles through example prompts with a soft cross-fade.
 * Pauses while `paused` (the field is focused or has text).
 */
export function useCyclingHint(hints: readonly string[], paused: boolean) {
  const [index, setIndex] = useState(0)
  const [fading, setFading] = useState(false)

  // A new list of hints starts from its first one
  const [lastHints, setLastHints] = useState(hints)
  if (hints !== lastHints) {
    setLastHints(hints)
    setIndex(0)
    setFading(false)
  }

  useEffect(() => {
    if (paused || hints.length < 2) return
    let swap: ReturnType<typeof setTimeout> | undefined
    const cycle = setInterval(() => {
      setFading(true)
      swap = setTimeout(() => {
        setIndex((i) => (i + 1) % hints.length)
        setFading(false)
      }, FADE_FOR)
    }, SHOW_FOR)
    return () => {
      clearInterval(cycle)
      clearTimeout(swap)
      setFading(false)
    }
  }, [hints, paused])

  return { hint: hints[index % Math.max(hints.length, 1)] ?? '', fading }
}
