import { FormEvent, useState } from 'react'
import * as api from '../api/endpoints/proposals'
import type { GapFillNext, ProposalForm } from '../types/proposal'

function badge(status: string) {
  const s = status || 'missing'
  const color = s === 'answered' ? '#1f6a5a' : s === 'uncertain' ? '#9a6700' : '#b42318'
  return <span style={{ color, fontWeight: 600, fontSize: 12, textTransform: 'uppercase' }}>{s}</span>
}

export function ProposalPage() {
  const [file, setFile] = useState<File | null>(null)
  const [proposal, setProposal] = useState<ProposalForm | null>(null)
  const [gap, setGap] = useState<GapFillNext | null>(null)
  const [gapAnswer, setGapAnswer] = useState('')
  const [loading, setLoading] = useState('')
  const [error, setError] = useState<string | null>(null)

  const run = async (label: string, fn: () => Promise<void>) => {
    setLoading(label); setError(null)
    try { await fn() } catch (e: any) { setError(e?.message || 'Something failed') } finally { setLoading('') }
  }

  const onUpload = async (e: FormEvent) => {
    e.preventDefault()
    if (!file) return
    await run('Uploading, extracting questions, and mapping answers...', async () => {
      const p = await api.uploadProposal(file)
      setProposal(p)
      setGap(null)
      if (p.status === 'extract_failed') {
        // Never show guessed questions; say what went wrong instead.
        setError(p.extract_error || "Couldn't read the form. Upload a proposal form (PDF, JPG or PNG) and try again.")
        return
      }
      if (p.status === 'extracted_match_failed') {
        // Without a successful match every question looks "missing"; don't re-ask them all.
        setError('Could not match the proposal questions with your saved medical history. Click "Re-match" to retry.')
        return
      }
      // If there are missing/uncertain answers, load first gap-fill question automatically.
      const hasMissing = (p.questions || []).some((q) => q.status !== 'answered' && q.status !== 'skipped')
      if (p.status === 'matched' && (p.questions || []).length > 0 && hasMissing) {
        try {
          const g = await api.nextGapFill(p.id)
          setGap(g)
        } catch {
          // ignore; user can click "Answer missing"
        }
      }
    })
  }

  const onExtract = () => proposal && run('Extracting questions...', async () => {
    setProposal(await api.extractProposal(proposal.id))
  })

  const onMatch = () => proposal && run('Matching with saved medical history...', async () => {
    const p = await api.matchProposal(proposal.id)
    setProposal(p)
    const g = await api.nextGapFill(p.id)
    setGap(g)
  })

  const onLoadGap = () => proposal && run('Loading next question...', async () => {
    setGap(await api.nextGapFill(proposal.id))
  })

  const onAnswerGap = async (e: FormEvent) => {
    e.preventDefault()
    if (!proposal || !gap?.question || !gapAnswer.trim()) return
    await run('Saving answer...', async () => {
      const next = await api.answerGapFill(proposal.id, gap!.question!.proposal_question_id, gapAnswer.trim())
      setGap(next)
      setGapAnswer('')
      setProposal(await api.getProposal(proposal.id))
    })
  }

  // Skipped (non-health) fields are kept in the data but never shown.
  const questions = (proposal?.questions || []).filter(q => q.status !== 'skipped')
  const missingCount = questions.filter(q => q.status !== 'answered').length

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <p className="eyebrow">Proposal</p>
          <h1>Insurance proposal form</h1>
          <p className="muted">Upload your proposal form (image/PDF). Extraction and answer mapping run automatically. If anything is missing, we’ll ask follow-up questions.</p>
        </div>
      </div>

      {error && <div className="error" style={{ marginBottom: 16 }}>{error}</div>}
      {loading && <div className="muted" style={{ marginBottom: 16 }}>{loading}</div>}

      <div className="card-grid">
        <div className="info-card">
          <h3>1. Upload proposal form</h3>
          <form onSubmit={onUpload} className="form">
            <label>
              Proposal form (JPG/PNG/PDF)
              <input type="file" accept=".jpg,.jpeg,.png,.pdf,image/jpeg,image/png,application/pdf" onChange={(e) => setFile(e.target.files?.[0] || null)} />
            </label>
            <button type="submit" disabled={!file || !!loading}>{loading === 'Uploading...' ? 'Uploading...' : 'Upload'}</button>
          </form>
          {proposal && <p className="muted small">Uploaded: {proposal.original_name} (status: {proposal.status})</p>}
        </div>

        <div className="info-card">
          <h3>2. Extract & match (automatic)</h3>
          <p className="muted">Runs automatically on upload. Use these buttons only to retry.</p>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button className="secondary" onClick={onExtract} disabled={!proposal || !!loading}>Re-extract</button>
            <button className="secondary" onClick={onMatch} disabled={!proposal || questions.length === 0 || !!loading}>Re-match</button>
          </div>
        </div>
      </div>

      {gap && !gap.done && gap.question && (
        <div className="info-card" style={{ marginTop: 16 }}>
          <h3>Missing info needed ({gap.remaining} remaining)</h3>
          <p className="muted">{gap.question.message || 'Please answer this to complete the proposal.'}</p>
          <p><strong>Proposal question:</strong> {gap.question.original_question}</p>
          <form onSubmit={onAnswerGap} className="form">
            <label>
              {gap.question.question}
              <textarea rows={3} value={gapAnswer} onChange={(e) => setGapAnswer(e.target.value)} placeholder="Your answer..." />
            </label>
            <button type="submit" disabled={!!loading || !gapAnswer.trim()}>Save answer</button>
          </form>
        </div>
      )}

      {gap?.done && questions.length > 0 && missingCount === 0 && (
        <div className="success-note" style={{ marginTop: 16 }}>All proposal questions have answers. Review below.</div>
      )}

      {questions.length > 0 && (
        <div className="info-card" style={{ marginTop: 16 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
            <h3>Proposal questions & answers</h3>
            {missingCount > 0 && proposal?.status === 'matched' && <button className="secondary" onClick={onLoadGap} disabled={!!loading}>Answer missing ({missingCount})</button>}
          </div>
          <div style={{ display: 'grid', gap: 12 }}>
            {questions.map((q) => (
              <div key={q.id} style={{ border: '1px solid var(--border)', borderRadius: 10, padding: 14 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, marginBottom: 6 }}>
                  <strong style={{ fontSize: 14 }}>{q.order}. {q.question}</strong>
                  {badge(q.status)}
                </div>
                <div style={{ fontSize: 14 }}><span className="muted">Answer: </span>{q.answer || <span className="muted">Not answered yet</span>}</div>
                {q.source && <div className="muted small" style={{ marginTop: 6 }}>Source: {q.source}{q.reason ? ` — ${q.reason}` : ''}</div>}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
