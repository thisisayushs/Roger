import { useEffect, useState } from 'react'

const STEPS = ['Reading your request', 'Thinking it through', 'Checking the details']
const STEP_EVERY = 1800

/** Shimmering status shown while Roger works on a reply. */
export function StatusLine() {
  const [step, setStep] = useState(0)

  useEffect(() => {
    const timer = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), STEP_EVERY)
    return () => clearInterval(timer)
  }, [])

  return (
    <p role="status" className="m-0 text-[17px]">
      <span key={step} className="inline-block animate-rise">
        <span className="animate-shimmer text-shimmer motion-reduce:animate-none">
          {STEPS[step]}
        </span>
      </span>
    </p>
  )
}
