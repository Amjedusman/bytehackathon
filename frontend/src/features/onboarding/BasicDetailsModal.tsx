import { FormEvent, KeyboardEvent, useMemo, useRef, useState } from 'react'
import { ApiError } from '../../api/client'
import { saveBasicDetails } from '../../api/endpoints/onboarding'
import type { Gender } from '../../types/onboarding'

type Props = {
  onCompleted: () => Promise<void> | void
}

const GENDER_OPTIONS: { value: Gender; label: string }[] = [
  { value: 'male', label: 'Male' },
  { value: 'female', label: 'Female' },
  { value: 'other', label: 'Other' },
  { value: 'prefer_not_to_say', label: 'Prefer not to say' },
]

const MIN_YEAR = 1900

/** Returns YYYY-MM-DD when the three parts form a real past date, otherwise null. */
function toIsoDate(dd: string, mm: string, yyyy: string, today: Date): string | null {
  if (dd.length !== 2 || mm.length !== 2 || yyyy.length !== 4) return null
  const d = Number(dd), m = Number(mm), y = Number(yyyy)
  if (y < MIN_YEAR || m < 1 || m > 12 || d < 1) return null
  const date = new Date(Date.UTC(y, m - 1, d))
  // Rejects 31/02 and similar: Date rolls them over.
  if (date.getUTCFullYear() !== y || date.getUTCMonth() !== m - 1 || date.getUTCDate() !== d) return null
  if (date.getTime() > today.getTime()) return null
  return `${yyyy}-${mm}-${dd}`
}

export function BasicDetailsModal({ onCompleted }: Props) {
  const [dd, setDd] = useState('')
  const [mm, setMm] = useState('')
  const [yyyy, setYyyy] = useState('')
  const [gender, setGender] = useState<Gender | ''>('')
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const ddRef = useRef<HTMLInputElement>(null)
  const mmRef = useRef<HTMLInputElement>(null)
  const yyyyRef = useRef<HTMLInputElement>(null)

  const today = useMemo(() => new Date(), [])
  const isoDate = toIsoDate(dd, mm, yyyy, today)

  // Digits only; move focus forward as soon as a part is complete.
  const digits = (value: string, max: number) => value.replace(/\D/g, '').slice(0, max)
  const onDay = (v: string) => {
    const next = digits(v, 2)
    setDd(next)
    if (next.length === 2) mmRef.current?.focus()
  }
  const onMonth = (v: string) => {
    const next = digits(v, 2)
    setMm(next)
    if (next.length === 2) yyyyRef.current?.focus()
  }
  const onYear = (v: string) => setYyyy(digits(v, 4))

  // Backspace in an empty part moves back to the previous part.
  const onBack = (e: KeyboardEvent<HTMLInputElement>, prev: HTMLInputElement | null, empty: boolean) => {
    if (e.key === 'Backspace' && empty && prev) {
      prev.focus()
    }
  }

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)

    if (!isoDate) {
      setError('Enter a real date of birth, in the past.')
      return
    }
    if (!gender) {
      setError('Choose one option for gender.')
      return
    }

    setSubmitting(true)
    try {
      await saveBasicDetails({ date_of_birth: isoDate, gender })
      await onCompleted()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not save. Please try again.')
    } finally {
      setSubmitting(false)
    }
  }

  const dobInvalid = (dd.length === 2 || mm.length === 2 || yyyy.length === 4) && !isoDate

  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="basic-title">
      <form className="gate" onSubmit={onSubmit} noValidate>
        <p className="gate-tag">
          <span className="pulse" aria-hidden="true" /> Profile · required
        </p>
        <h2 id="basic-title">Two details to begin</h2>
        <p className="gate-lede">Your age and gender decide which health questions apply to you.</p>

        <fieldset className="gate-field">
          <legend>Date of birth</legend>
          <div className="dob" role="group" aria-label="Date of birth, day month year">
            <input
              className="seg seg-dd"
              inputMode="numeric"
              placeholder="DD"
              aria-label="Day"
              ref={ddRef}
              value={dd}
              onChange={(e) => onDay(e.target.value)}
              autoFocus
              autoComplete="off"
            />
            <span className="sep">/</span>
            <input
              ref={mmRef}
              className="seg seg-mm"
              inputMode="numeric"
              placeholder="MM"
              aria-label="Month"
              value={mm}
              onChange={(e) => onMonth(e.target.value)}
              onKeyDown={(e) => onBack(e, ddRef.current, mm === '')}
              autoComplete="off"
            />
            <span className="sep">/</span>
            <input
              ref={yyyyRef}
              className="seg seg-yyyy"
              inputMode="numeric"
              placeholder="YYYY"
              aria-label="Year"
              value={yyyy}
              onChange={(e) => onYear(e.target.value)}
              onKeyDown={(e) => onBack(e, mmRef.current, yyyy === '')}
              autoComplete="off"
            />
          </div>
          <span className={`gate-hint ${dobInvalid ? 'bad' : ''}`}>
            {dobInvalid ? 'Check the date: a real day and month, a year from 1900, and not in the future.' : isoDate ? `Recorded as ${isoDate}` : 'Day, month, year'}
          </span>
        </fieldset>

        <fieldset className="gate-field">
          <legend>Gender</legend>
          <div className="chips" role="radiogroup" aria-label="Gender">
            {GENDER_OPTIONS.map((opt) => (
              <label key={opt.value} className={`chip ${gender === opt.value ? 'on' : ''}`}>
                <input
                  type="radio"
                  name="gender"
                  value={opt.value}
                  checked={gender === opt.value}
                  onChange={() => setGender(opt.value)}
                />
                {opt.label}
              </label>
            ))}
          </div>
        </fieldset>

        {error && <p className="gate-error" role="alert">{error}</p>}

        <button type="submit" className="gate-cta" disabled={submitting || !isoDate || !gender}>
          {submitting ? 'Saving…' : 'Continue'}
          <span aria-hidden="true">→</span>
        </button>
      </form>
    </div>
  )
}
