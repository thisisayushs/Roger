import { PromptField } from './PromptField'

const HINTS = [
  'Heathrow this weekend',
  'Tokyo, landing in the morning',
  'Rome, no red-eyes',
  'Singapore via a few hours in Zurich',
  'Lisbon Friday, back by Monday',
  'Direct to Paris, after 9am',
  'Seoul, one short layover',
]

/** The opening screen: one question, one field. */
export function Hero({ onStart }: { onStart: (text: string) => void }) {
  return (
    <div className="flex h-full items-center justify-center px-4 sm:px-19">
      <div className="flex w-full flex-col items-center gap-7">
        <h1 className="m-0 text-[30px] font-semibold tracking-[-0.01em] select-none">Where to?</h1>
        <PromptField label="Tell Roger where you want to fly" hints={HINTS} onSubmit={onStart} sendHintWhenEmpty className="max-w-105" />
      </div>
    </div>
  )
}
