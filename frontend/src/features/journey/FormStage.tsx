import { ChangeEvent, useState } from 'react'
import * as proposalApi from '../../api/endpoints/proposals'
import type { ProposalForm } from '../../types/proposal'
import { FAILED_STATUSES, failureMessage } from './status'
import { BackLink, Notice, Thinking } from './shared'

type Props = {
  /** The last upload, when it failed. Null when the customer has not uploaded yet. */
  failed: ProposalForm | null
  onResult: (p: ProposalForm) => void
  onReset: () => void
  /** Set when a usable form is already saved, so the customer can return to their answers. */
  onBack?: () => void
}

const ACCEPT = '.pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png'

export function FormStage({ failed, onResult, onReset, onBack }: Props) {
  const [busy, setBusy] = useState<'upload' | 'retry' | null>(null)
  const [error, setError] = useState<string | null>(null)

  const upload = async (file: File) => {
    setBusy('upload')
    setError(null)
    try {
      onResult(await proposalApi.uploadProposal(file))
    } catch (e: any) {
      setError(e?.message || 'The upload did not finish. Please try again.')
    } finally {
      setBusy(null)
    }
  }

  const onPick = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (file) void upload(file)
  }

  // Retry only the step that failed: re-reading the form, or re-checking it against the history.
  const retry = async () => {
    if (!failed) return
    setBusy('retry')
    setError(null)
    try {
      const needsReread = failed.status === 'extract_failed' || failed.status === 'upload_extract_failed'
      onResult(needsReread ? await proposalApi.extractProposal(failed.id) : await proposalApi.matchProposal(failed.id))
    } catch (e: any) {
      setError(e?.message || 'Still not working. Please try again.')
    } finally {
      setBusy(null)
    }
  }

  if (busy === 'upload') {
    return (
      <section>
        <h2>Reading your form</h2>
        <Thinking label="Reading the questions and checking them against your history" />
        <p className="progress-note muted">Keep this page open. A digital PDF is quicker than a scan.</p>
      </section>
    )
  }

  if (failed && FAILED_STATUSES.has(failed.status)) {
    const canRetry = failed.status !== 'needs_confirmed_history'
    return (
      <section>
        <h2>We could not use this form</h2>
        <Notice>{failureMessage(failed)}</Notice>
        {error && <Notice>{error}</Notice>}
        <div className="actions">
          {canRetry && (
            <button onClick={() => void retry()} disabled={busy !== null}>
              {busy === 'retry' ? 'Trying again…' : 'Try again'}
            </button>
          )}
          <button className="quiet" onClick={onReset} disabled={busy !== null}>
            Use a different form
          </button>
        </div>
      </section>
    )
  }

  return (
    <section>
      {onBack && <BackLink label="Back to your answers" onClick={onBack} />}
      <h2>Upload your proposal form</h2>
      <p className="lede">We read only the health and lifestyle questions. Everything else on the form is left alone.</p>

      <label className="drop">
        <strong>Choose the form</strong>
        <span>PDF, JPG or PNG</span>
        <input type="file" accept={ACCEPT} onChange={onPick} />
      </label>

      {error && (
        <div style={{ marginTop: 20 }}>
          <Notice>{error}</Notice>
        </div>
      )}
    </section>
  )
}
