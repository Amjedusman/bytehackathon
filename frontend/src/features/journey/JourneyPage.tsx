import { useCallback, useEffect, useState } from 'react'
import { useAuth } from '../auth/AuthContext'
import * as interviewApi from '../../api/endpoints/interview'
import * as proposalApi from '../../api/endpoints/proposals'
import type { InterviewQuestion, InterviewTurn } from '../../types/interview'
import type { ProposalForm } from '../../types/proposal'
import { Stepper } from './Stepper'
import { InterviewStage, type HistoryItem } from './InterviewStage'
import { SummaryStage } from './SummaryStage'
import { FormStage } from './FormStage'
import { ReviewStage } from './ReviewStage'
import { DoneStage } from './DoneStage'
import { FAILED_STATUSES } from './status'
import { Notice } from './shared'

type Stage = 'loading' | 'error' | 'interview' | 'summary' | 'form' | 'review' | 'done'

const STEP_INDEX: Record<Stage, number> = {
  loading: 0,
  error: 0,
  interview: 0,
  summary: 1,
  form: 2,
  review: 3,
  done: 4,
}

function historyFrom(turns: InterviewTurn[]): HistoryItem[] {
  return turns
    .filter((t) => t.answered_at)
    .map((t) => ({ question: t.question, answer: t.answer_text || (t.vision_reason ? 'Attached a document' : '') }))
}

/** Where the customer should be, given the saved form. */
function stageForProposal(p: ProposalForm | null): Stage {
  if (!p) return 'form'
  if (p.status === 'ready') return 'done'
  if (FAILED_STATUSES.has(p.status) || p.status === 'uploaded') return 'form'
  return 'review'
}

/** A saved form that can be shown on the review or done step. */
function isUsable(p: ProposalForm): boolean {
  return !FAILED_STATUSES.has(p.status) && p.status !== 'uploaded'
}

export function JourneyPage() {
  const { user, logout } = useAuth()
  const [stage, setStage] = useState<Stage>('loading')
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [opening, setOpening] = useState<{ question: InterviewQuestion; history: HistoryItem[] } | null>(null)
  const [proposal, setProposal] = useState<ProposalForm | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)

  const enterFormStep = useCallback(async () => {
    const p = await proposalApi.getCurrentProposal()
    setProposal(p)
    setStage(stageForProposal(p))
  }, [])

  const open = useCallback(async () => {
    setStage('loading')
    setLoadError(null)
    try {
      // One call starts or resumes the interview; the state call tells us whether it is already confirmed.
      const q = await interviewApi.startInterview()
      setSessionId(q.session_id)
      const state = await interviewApi.getInterview(q.session_id)
      if (state.status === 'completed') {
        await enterFormStep()
      } else if (q.question && q.turn_id) {
        setOpening({ question: q, history: historyFrom(state.turns) })
        setStage('interview')
      } else {
        setStage('summary')
      }
    } catch (e: any) {
      setLoadError(e?.message || 'Could not reach MediTrace.')
      setStage('error')
    }
  }, [enterFormStep])

  useEffect(() => {
    void open()
  }, [open])

  const onProposalResult = (p: ProposalForm) => {
    setProposal(p)
    setStage(stageForProposal(p))
  }

  const stepIndex = STEP_INDEX[stage]

  return (
    <div className="app-shell">
      <header className="topbar">
        <span className="brand">MediTrace</span>
        <div className="topbar-right">
          {user?.name && <span>{user.name}</span>}
          <button className="quiet" onClick={() => void logout()}>
            Sign out
          </button>
        </div>
      </header>

      {stage !== 'loading' && stage !== 'error' && <Stepper current={stepIndex} />}

      <main className="stage">
        {stage === 'loading' && <p className="whisper">Preparing your session…</p>}

        {stage === 'error' && (
          <section>
            <h2>We could not open your session</h2>
            <Notice>{loadError}</Notice>
            <div className="actions" style={{ marginTop: 20 }}>
              <button onClick={() => void open()}>Try again</button>
            </div>
          </section>
        )}

        {stage === 'interview' && opening && sessionId && (
          <InterviewStage
            key={opening.question.turn_id ?? 'interview'}
            initialQuestion={opening.question}
            initialHistory={opening.history}
            onFinished={() => setStage('summary')}
          />
        )}

        {stage === 'summary' && sessionId && <SummaryStage sessionId={sessionId} onConfirmed={() => void enterFormStep()} />}

        {stage === 'form' && (
          <FormStage
            failed={proposal && FAILED_STATUSES.has(proposal.status) ? proposal : null}
            onResult={onProposalResult}
            onReset={() => setProposal(null)}
            onBack={proposal && isUsable(proposal) ? () => setStage(stageForProposal(proposal)) : undefined}
          />
        )}

        {stage === 'review' && proposal && (
          <ReviewStage
            key={proposal.id}
            proposal={proposal}
            onConfirmed={onProposalResult}
            onUploadDifferentForm={() => setStage('form')}
          />
        )}

        {stage === 'done' && proposal && (
          <DoneStage proposal={proposal} onUploadAnotherForm={() => setStage('form')} />
        )}
      </main>
    </div>
  )
}
