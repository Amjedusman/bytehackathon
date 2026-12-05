import { FormEvent, useMemo, useState } from 'react'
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

export function BasicDetailsModal({ onCompleted }: Props) {
  const [dateOfBirth, setDateOfBirth] = useState('')
  const [gender, setGender] = useState<Gender | ''>('')
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const today = useMemo(() => new Date().toISOString().slice(0, 10), [])

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)

    if (!dateOfBirth || !gender) {
      setError('Please fill in all required fields.')
      return
    }

    setSubmitting(true)
    try {
      await saveBasicDetails({ date_of_birth: dateOfBirth, gender })
      await onCompleted()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to save basic details')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" aria-label="Basic details">
      <div className="modal-card">
        <p className="eyebrow">Welcome</p>
        <h2>Basic details</h2>
        <p className="muted">Please add a few details to continue. This is required for your medical history workflow.</p>

        <form onSubmit={onSubmit} className="form">
          <label>
            Date of birth <span className="required">*</span>
            <input
              type="date"
              value={dateOfBirth}
              onChange={(e) => setDateOfBirth(e.target.value)}
              required
              max={today}
              min="1900-01-01"
            />
          </label>

          <label>
            Gender <span className="required">*</span>
            <select value={gender} onChange={(e) => setGender(e.target.value as Gender | '')} required>
              <option value="">Select gender</option>
              {GENDER_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>

          {error && <div className="error">{error}</div>}

          <button type="submit" disabled={submitting}>
            {submitting ? 'Saving...' : 'Save and continue'}
          </button>
        </form>
      </div>
    </div>
  )
}
