import { useEffect, useRef, useState } from 'react'
import * as interviewApi from '../../api/endpoints/interview'
import type { InterviewSummaryResponse } from '../../types/interview'
import { Notice, Thinking } from './shared'

type Props = {
  sessionId: string
  onConfirmed: () => void
}

export function SummaryStage({ sessionId, onConfirmed }: Props) {
  const [summary, setSummary] = useState<InterviewSummaryResponse | null>(null)
  const [busy, setBusy] = useState<'prepare' | 'confirm' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const started = useRef(false)

  const prepare = async () => {
    setBusy('prepare')
    setError(null)
    try {
      // Reuse a summary that already exists; otherwise write one now, without a click.
      let s: InterviewSummaryResponse
      try {
        s = await interviewApi.getSummary(sessionId)
      } catch {
        s = await interviewApi.generateSummary(sessionId)
      }
      setSummary(s)
      if (s.confirmed_by_user) onConfirmed()
    } catch (e: any) {
      setError(e?.message || 'Could not prepare your summary.')
    } finally {
      setBusy(null)
    }
  }

  useEffect(() => {
    // StrictMode runs effects twice in development; only prepare once.
    if (started.current) return
    started.current = true
    void prepare()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId])

  const confirm = async () => {
    setBusy('confirm')
    setError(null)
    try {
      await interviewApi.confirmSummary(sessionId)
      onConfirmed()
    } catch (e: any) {
      setError(e?.message || 'Could not confirm your summary.')
    } finally {
      setBusy(null)
    }
  }

  return (
    <section>
      <h2>This is your medical history</h2>
      <p className="lede">Read it through. Confirming it is what your proposal form will be answered from.</p>

      {busy === 'prepare' && <Thinking label="Writing your summary" />}

      {summary && (
        <article className="sheet">
          {summary.summary_text ? (
            <p>{summary.summary_text}</p>
          ) : (
            <details>
              <summary className="muted small">Summary details</summary>
              <pre>{JSON.stringify(summary.summary, null, 2)}</pre>
            </details>
          )}
        </article>
      )}

      {error && <Notice>{error}</Notice>}

      <div className="actions">
        {summary && !summary.confirmed_by_user && (
          <button onClick={() => void confirm()} disabled={busy !== null}>
            {busy === 'confirm' ? 'Confirming…' : 'Confirm this history'}
          </button>
        )}
        {error && !busy && (
          <button className="outline" onClick={() => void prepare()}>
            Try again
          </button>
        )}
      </div>
    </section>
  )
}
