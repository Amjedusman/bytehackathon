import { FormEvent, useEffect, useMemo, useRef, useState } from 'react'
import { useAuth } from '../features/auth/AuthContext'
import * as interviewApi from '../api/endpoints/interview'
import type { InterviewQuestion, InterviewTurn, InterviewSummaryResponse } from '../types/interview'

function formatCategory(cat: string | null) {
  if (!cat) return 'General'
  return cat.replace(/_/g, ' ').toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase())
}

export function InterviewPage() {
  const { user } = useAuth()
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [current, setCurrent] = useState<InterviewQuestion | null>(null)
  const [turns, setTurns] = useState<InterviewTurn[]>([])
  const [answerText, setAnswerText] = useState('')
  const [image, setImage] = useState<File | null>(null)
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [summaryLoading, setSummaryLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [summary, setSummary] = useState<InterviewSummaryResponse | null>(null)
  const fileRef = useRef<HTMLInputElement | null>(null)
  const bottomRef = useRef<HTMLDivElement | null>(null)

  const pendingTurnId = current?.turn_id ?? null
  const canAnswer = !!current?.question && !!pendingTurnId && !submitting

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const q = await interviewApi.startInterview()
      setSessionId(q.session_id)
      setCurrent(q)
      const state = await interviewApi.getInterview(q.session_id)
      setTurns(state.turns)
      if (state.status === 'review_required' || state.status === 'completed') {
        try {
          const s = await interviewApi.getSummary(q.session_id)
          setSummary(s)
        } catch {
          // summary may not exist yet
        }
      }
    } catch (e: any) {
      setError(e?.message || 'Failed to start interview')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
  }, [])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [turns.length, current?.turn_id, summary?.summary_text])

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!sessionId || !pendingTurnId) return
    if (!answerText.trim() && !image) {
      setError('Please enter an answer or upload an image.')
      return
    }
    setSubmitting(true)
    setError(null)
    try {
      const res = await interviewApi.answerInterview({
        sessionId,
        turnId: pendingTurnId,
        answerText: answerText.trim(),
        image,
      })
      setAnswerText('')
      setImage(null)
      if (fileRef.current) fileRef.current.value = ''
      setCurrent(res)
      const state = await interviewApi.getInterview(sessionId)
      setTurns(state.turns)
      if (!res.question) {
        // interview moved to review/complete; fetch or generate summary if exists
        try {
          const s = await interviewApi.getSummary(sessionId)
          setSummary(s)
        } catch {
          // no summary yet
        }
      }
    } catch (e: any) {
      setError(e?.message || 'Failed to submit answer')
    } finally {
      setSubmitting(false)
    }
  }

  const onGenerateSummary = async () => {
    if (!sessionId) return
    setSummaryLoading(true)
    setError(null)
    try {
      const s = await interviewApi.generateSummary(sessionId)
      setSummary(s)
      const state = await interviewApi.getInterview(sessionId)
      setTurns(state.turns)
      setCurrent((prev) => (prev ? { ...prev, question: null, status: s.status } : prev))
    } catch (e: any) {
      setError(e?.message || 'Failed to generate summary')
    } finally {
      setSummaryLoading(false)
    }
  }

  const onConfirmSummary = async () => {
    if (!sessionId) return
    setSummaryLoading(true)
    setError(null)
    try {
      await interviewApi.confirmSummary(sessionId)
      const s = await interviewApi.getSummary(sessionId)
      setSummary(s)
      setCurrent((prev) => (prev ? { ...prev, status: 'completed', question: null } : prev))
    } catch (e: any) {
      setError(e?.message || 'Failed to confirm summary')
    } finally {
      setSummaryLoading(false)
    }
  }

  const answeredTurns = useMemo(() => turns.filter((t) => t.answer_text !== null || t.vision_reason !== null || t.answered_at), [turns])

  if (loading) return <div className="centered muted">Loading interview...</div>

  return (
    <div className="page interview-page">
      <div className="page-header">
        <div>
          <p className="eyebrow">DECLARE</p>
          <h1>Medical disclosure interview</h1>
          <p className="muted">
            Answer in your own words. {user?.name ? `${user.name}, your` : 'Your'} answers are saved as you go.
          </p>
        </div>
      </div>

      {error && <div className="error" style={{ marginBottom: 16 }}>{error}</div>}

      <div className="chat-card">
        <div className="chat-history">
          {answeredTurns.length === 0 && !current?.question && (
            <p className="muted">No interview turns yet.</p>
          )}

          {answeredTurns.map((t) => (
            <div key={t.id} className="turn">
              <div className="bubble bubble-ai">
                <div className="bubble-meta">DECLARE · {formatCategory(t.category)}</div>
                <div>{t.question}</div>
              </div>
              <div className="bubble bubble-user">
                <div className="bubble-meta">You</div>
                <div>{t.answer_text || <span className="muted">(Image uploaded)</span>}</div>
                {t.vision_reason && (
                  <div className="vision-note">
                    <strong>Image analysis (reason):</strong> {t.vision_reason}
                  </div>
                )}
              </div>
            </div>
          ))}

          {current?.question && (
            <div className="turn">
              <div className="bubble bubble-ai current">
                <div className="bubble-meta">DECLARE · {formatCategory(current.category)}</div>
                {current.message && <div className="ack">{current.message}</div>}
                <div>{current.question}</div>
              </div>
            </div>
          )}

          {!current?.question && (
            <div className="bubble bubble-ai">
              <div className="bubble-meta">DECLARE</div>
              <div>{current?.message || 'Interview questions are complete. You can generate your disclosure summary for review.'}</div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        {current?.question && (
          <form onSubmit={onSubmit} className="answer-form">
            <label>
              Your answer
              <textarea
                value={answerText}
                onChange={(e) => setAnswerText(e.target.value)}
                rows={4}
                placeholder="Type your answer in your own words..."
              />
            </label>

            {current.allow_image_upload && (
              <label>
                Upload image/document (optional, jpg/png/pdf)
                <input
                  ref={fileRef}
                  type="file"
                  accept=".jpg,.jpeg,.png,.pdf,image/jpeg,image/png,application/pdf"
                  onChange={(e) => setImage(e.target.files?.[0] || null)}
                />
                {image && <span className="muted small">Selected: {image.name}</span>}
              </label>
            )}

            <div className="answer-actions">
              <button type="submit" disabled={!canAnswer}>
                {submitting ? 'Submitting...' : 'Submit answer'}
              </button>
              {current.allow_image_upload && <span className="muted small">You can upload a prescription, medicine photo, or report if helpful.</span>}
            </div>
          </form>
        )}

        {!current?.question && (
          <div className="summary-actions">
            {!summary && (
              <button onClick={() => void onGenerateSummary()} disabled={summaryLoading || !sessionId}>
                {summaryLoading ? 'Generating summary...' : 'Generate disclosure summary'}
              </button>
            )}
            {summary && !summary.confirmed_by_user && (
              <button onClick={() => void onConfirmSummary()} disabled={summaryLoading}>
                {summaryLoading ? 'Confirming...' : 'Confirm summary'}
              </button>
            )}
            {summary?.confirmed_by_user && <div className="success-note">Summary confirmed. You can proceed to the next workflow step.</div>}
          </div>
        )}
      </div>

      {summary && (
        <div className="info-card" style={{ marginTop: 16 }}>
          <h3>Disclosure summary</h3>
          {summary.summary_text && <p style={{ whiteSpace: 'pre-wrap' }}>{summary.summary_text}</p>}
          <details>
            <summary>View structured summary (JSON)</summary>
            <pre className="json-block">{JSON.stringify(summary.summary, null, 2)}</pre>
          </details>
        </div>
      )}
    </div>
  )
}
