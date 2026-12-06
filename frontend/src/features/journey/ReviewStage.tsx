import { useState } from 'react'
import * as proposalApi from '../../api/endpoints/proposals'
import type { ProposalForm, ProposalQuestion } from '../../types/proposal'
import { activeQuestions, dotClass, isOpen, sourceLabel } from './status'
import { BackLink, Notice } from './shared'

type Props = {
  proposal: ProposalForm
  onConfirmed: (p: ProposalForm) => void
  onUploadDifferentForm: () => void
}

type Editing = { id: string; draft: string } | null

export function ReviewStage({ proposal: initial, onConfirmed, onUploadDifferentForm }: Props) {
  const [proposal, setProposal] = useState<ProposalForm>(initial)
  const [editing, setEditing] = useState<Editing>(null)
  const [saving, setSaving] = useState<string | null>(null)
  const [checked, setChecked] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const questions = activeQuestions(proposal)
  const openCount = questions.filter(isOpen).length

  const save = async (qid: string, text: string) => {
    const value = text.trim()
    if (!value) return
    setSaving(qid)
    setError(null)
    try {
      // Answers entered here are saved directly. No model call, so it is instant.
      setProposal(await proposalApi.editQuestionAnswer(proposal.id, qid, value))
      setEditing(null)
    } catch (e: any) {
      setError(e?.message || 'Could not save that answer. Please try again.')
    } finally {
      setSaving(null)
    }
  }

  const confirm = async () => {
    setConfirming(true)
    setError(null)
    try {
      onConfirmed(await proposalApi.confirmProposal(proposal.id))
    } catch (e: any) {
      setError(e?.message || 'Could not confirm. Check that every question has an answer.')
    } finally {
      setConfirming(false)
    }
  }

  return (
    <section>
      <BackLink label="Upload a different form" onClick={onUploadDifferentForm} />
      <h2>Check each answer</h2>
      <p className="lede">Every answer shows where it came from. Change anything that is not right.</p>

      <ol className="ledger">
        {questions.map((q) => (
          <Row
            key={q.id}
            q={q}
            editing={editing?.id === q.id ? editing.draft : null}
            saving={saving === q.id}
            onStartEdit={(draft) => setEditing({ id: q.id, draft })}
            onDraft={(draft) => setEditing({ id: q.id, draft })}
            onCancel={() => setEditing(null)}
            onSave={(text) => void save(q.id, text)}
          />
        ))}
      </ol>

      {error && (
        <div style={{ marginTop: 20 }}>
          <Notice>{error}</Notice>
        </div>
      )}

      <div className="confirm-bar no-print">
        {openCount > 0 ? (
          <span className="muted">{openCount} {openCount === 1 ? 'answer' : 'answers'} still to add</span>
        ) : (
          <label className="check">
            <input type="checkbox" checked={checked} onChange={(e) => setChecked(e.target.checked)} />
            I have checked these answers
          </label>
        )}
        <button onClick={() => void confirm()} disabled={openCount > 0 || !checked || confirming}>
          {confirming ? 'Confirming…' : 'Confirm answers'}
        </button>
      </div>

      <p className="disclaimer">MediTrace helps prepare accurate answers. It does not decide eligibility.</p>
    </section>
  )
}

type RowProps = {
  q: ProposalQuestion
  editing: string | null
  saving: boolean
  onStartEdit: (draft: string) => void
  onDraft: (draft: string) => void
  onCancel: () => void
  onSave: (text: string) => void
}

function Row({ q, editing, saving, onStartEdit, onDraft, onCancel, onSave }: RowProps) {
  const answered = q.status === 'answered' && (q.answer || '').trim() !== ''
  const label = sourceLabel(q)

  return (
    <li className="row">
      <p className="row-q">
        <span className="n">{q.order}.</span>
        {q.question}
      </p>
      <span className="row-meta">
        <span className={`dot ${dotClass(q)}`} />
        {label ?? (answered ? '' : 'Needs an answer')}
      </span>

      <div className="row-body">
        {editing !== null ? (
          <>
            <textarea
              rows={2}
              value={editing}
              onChange={(e) => onDraft(e.target.value)}
              aria-label={`Answer to question ${q.order}`}
              autoFocus
            />
            <div className="row-actions">
              <button onClick={() => onSave(editing)} disabled={saving || !editing.trim()}>
                {saving ? 'Saving…' : 'Save'}
              </button>
              <button className="quiet" onClick={onCancel} disabled={saving}>
                Cancel
              </button>
            </div>
          </>
        ) : answered ? (
          <>
            <p className="answer">{q.answer}</p>
            <div className="row-actions">
              <button className="quiet" onClick={() => onStartEdit(q.answer || '')}>
                Change
              </button>
            </div>
          </>
        ) : q.status === 'needs_confirmation' && q.suggested_answer ? (
          <>
            <p className="suggest">
              Suggested: <strong>{q.suggested_answer}</strong>
            </p>
            <div className="row-actions">
              <button onClick={() => onSave(q.suggested_answer || '')} disabled={saving}>
                {saving ? 'Saving…' : 'Use this'}
              </button>
              <button className="quiet" onClick={() => onStartEdit('')}>
                Answer differently
              </button>
            </div>
          </>
        ) : (
          <div className="row-actions">
            <button className="outline" onClick={() => onStartEdit('')}>
              Answer
            </button>
          </div>
        )}

        {q.evidence && (
          <details className="why">
            <summary>Why this answer</summary>
            <p>{q.evidence}</p>
          </details>
        )}
      </div>
    </li>
  )
}
