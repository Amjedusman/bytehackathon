import type { ProposalForm } from '../../types/proposal'
import { activeQuestions } from './status'

type Props = {
  proposal: ProposalForm
  onUploadAnotherForm: () => void
}

/** Confirmed answers, read-only. Print to keep a copy, or start again with another form. */
export function DoneStage({ proposal, onUploadAnotherForm }: Props) {
  const questions = activeQuestions(proposal)
  return (
    <section>
      <h2>Your answers are confirmed</h2>
      <p className="lede">Keep a copy for your records, or print it to attach to the proposal.</p>

      <div className="actions no-print" style={{ margin: '24px 0 8px' }}>
        <button onClick={() => window.print()}>Print or save as PDF</button>
        <button className="outline" onClick={onUploadAnotherForm}>
          Upload another form
        </button>
      </div>

      <div className="print-area">
        <h3 style={{ marginTop: 24 }}>{proposal.original_name}</h3>
        <ol className="done-list">
          {questions.map((q) => (
            <li key={q.id}>
              <p className="past-q">
                {q.order}. {q.question}
              </p>
              <p className="answer">{q.answer}</p>
            </li>
          ))}
        </ol>
        <p className="disclaimer">MediTrace helps prepare accurate answers. It does not decide eligibility.</p>
      </div>
    </section>
  )
}
