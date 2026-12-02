import { useRef, useState, type FormEvent } from 'react'
import { useCyclingHint } from '../hooks/useCyclingHint'

interface PromptFieldProps {
  label: string
  hints: readonly string[]
  onSubmit: (text: string) => void
  /** Sending an empty field sends the example that is showing. */
  sendHintWhenEmpty?: boolean
  disabled?: boolean
  className?: string
}

/** The pill-shaped input used to talk to Roger, with cycling example prompts. */
export function PromptField({
  label,
  hints,
  onSubmit,
  sendHintWhenEmpty = false,
  disabled = false,
  className = '',
}: PromptFieldProps) {
  const [value, setValue] = useState('')
  const [focused, setFocused] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const hasText = value.length > 0
  const { hint, fading } = useCyclingHint(hints, focused || hasText)

  function submit(event: FormEvent) {
    event.preventDefault()
    const text = value.trim() || (sendHintWhenEmpty ? hint : '')
    if (!text || disabled) return
    onSubmit(text)
    setValue('')
    input.current?.blur()
  }

  return (
    <form
      onSubmit={submit}
      onClick={() => input.current?.focus()}
      autoComplete="off"
      className={`relative flex h-13 w-full cursor-text items-center rounded-full pr-2 pl-5.5 transition-[background-color,box-shadow] duration-300 ${
        focused ? 'bg-white/6 hairline-lit' : 'bg-surface hairline'
      } ${className}`}
    >
      <span
        aria-hidden="true"
        className={`pointer-events-none absolute right-13.5 left-5.5 truncate text-base tracking-[0.005em] text-white/28 select-none ${
          focused || hasText
            ? 'blur-out transition-[opacity,filter] duration-300'
            : fading
              ? 'blur-out transition-[opacity,filter] duration-1200 ease-in-out'
              : 'transition-[opacity,filter] duration-1200 ease-in-out'
        }`}
      >
        {hint}
      </span>
      <input
        ref={input}
        type="text"
        value={value}
        onChange={(e) => setValue(e.target.value)}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        spellCheck={false}
        aria-label={label}
        className="min-w-0 flex-1 bg-transparent text-base tracking-[0.005em] text-ink caret-ink outline-none"
      />
      <button
        type="submit"
        aria-label="Send"
        disabled={disabled}
        className={`ml-2.5 grid size-9 flex-none cursor-pointer place-items-center rounded-full transition-[background-color,color,scale] duration-250 active:scale-92 disabled:cursor-default ${
          hasText ? 'bg-white text-black' : 'bg-white/6 text-white/30'
        }`}
      >
        <svg viewBox="0 0 16 16" className="size-4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M8 13V3M3.5 7.5 8 3l4.5 4.5" />
        </svg>
      </button>
    </form>
  )
}
