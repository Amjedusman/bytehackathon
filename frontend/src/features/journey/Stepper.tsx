export const STEP_LABELS = ['Your history', 'Confirm', 'Form', 'Review'] as const
const NUMERALS = ['i', 'ii', 'iii', 'iv']

/** `current` is 0..3 for an open step, 4 when every step is finished. */
export function Stepper({ current }: { current: number }) {
  return (
    <ol className="stepper" aria-label="Progress">
      {STEP_LABELS.map((label, i) => {
        const cls = i < current ? 'done' : i === current ? 'current' : ''
        return (
          <li key={label} className={cls} aria-current={i === current ? 'step' : undefined}>
            <span className="numeral">{NUMERALS[i]}</span>
            {label}
          </li>
        )
      })}
    </ol>
  )
}
