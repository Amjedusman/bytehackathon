import type { ReactNode } from 'react'

export function Thinking({ label }: { label: string }) {
  return (
    <p className="thinking" role="status" aria-live="polite">
      <i /><i /><i />
      <span>{label}</span>
    </p>
  )
}

export function BackLink({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button type="button" className="quiet back" onClick={onClick}>
      ← {label}
    </button>
  )
}

export function Notice({ children }: { children: ReactNode }) {
  return (
    <p className="notice" role="alert">
      {children}
    </p>
  )
}
