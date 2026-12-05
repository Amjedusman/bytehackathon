import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../features/auth/AuthContext'
import { getBasicDetails } from '../api/endpoints/onboarding'
import type { BasicDetails } from '../types/onboarding'

const GENDER_LABELS: Record<string, string> = {
  male: 'Male',
  female: 'Female',
  other: 'Other',
  prefer_not_to_say: 'Prefer not to say',
}

export function HomePage() {
  const { user, logout } = useAuth()
  const [basicDetails, setBasicDetails] = useState<BasicDetails | null>(null)

  useEffect(() => {
    if (!user?.basic_details_completed) {
      setBasicDetails(null)
      return
    }
    let cancelled = false
    getBasicDetails()
      .then((data) => {
        if (!cancelled) setBasicDetails(data)
      })
      .catch(() => {
        // Non-blocking; the modal gate handles missing details.
      })
    return () => {
      cancelled = true
    }
  }, [user?.basic_details_completed])

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <p className="eyebrow">Hackie</p>
          <h1>Welcome, {user?.name}</h1>
          <p className="muted">You are signed in. The next workflow steps will appear here.</p>
        </div>
        <button className="secondary" onClick={() => void logout()}>
          Log out
        </button>
      </div>

      <div className="card-grid">
        <div className="info-card">
          <h3>Account</h3>
          <dl>
            <dt>Name</dt>
            <dd>{user?.name}</dd>
            <dt>Username</dt>
            <dd>{user?.username}</dd>
            <dt>Email</dt>
            <dd>{user?.email}</dd>
          </dl>
        </div>

        <div className="info-card">
          <h3>Basic details</h3>
          {basicDetails ? (
            <dl>
              <dt>Date of birth</dt>
              <dd>{basicDetails.date_of_birth}</dd>
              <dt>Gender</dt>
              <dd>{GENDER_LABELS[basicDetails.gender] ?? basicDetails.gender}</dd>
            </dl>
          ) : (
            <p className="muted">No basic details saved yet.</p>
          )}
        </div>

        <div className="info-card">
          <h3>Next step</h3>
          <p className="muted">Continue with the DECLARE medical disclosure interview.</p>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <Link to="/interview"><button>Start / continue interview</button></Link>
            <Link to="/proposal"><button className="secondary">Upload proposal form</button></Link>
          </div>
          <ol className="steps" style={{ marginTop: 16 }}>
            <li>Static medical questions (optional)</li>
            <li><strong>LLM-guided interview (current)</strong></li>
            <li>Medical history summary & confirmation</li>
            <li>Proposal upload, matching, and report</li>
          </ol>
        </div>
      </div>
    </div>
  )
}
