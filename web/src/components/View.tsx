import type { ReactNode } from 'react'

interface ViewProps {
  visible: boolean
  label: string
  className?: string
  children: ReactNode
}

/** A full-screen view that arrives and leaves with a soft blur fade. */
export function View({ visible, label, className = '', children }: ViewProps) {
  return (
    <section
      aria-label={label}
      aria-hidden={!visible}
      inert={!visible}
      className={`fixed inset-0 transition-[opacity,filter,scale] duration-600 ease-out ${
        visible ? 'opacity-100' : 'pointer-events-none scale-[0.98] opacity-0 blur-[14px]'
      } ${className}`}
    >
      {children}
    </section>
  )
}
