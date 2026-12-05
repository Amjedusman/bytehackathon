import type { ProposalForm, ProposalQuestion } from '../../types/proposal'

/** Statuses where the form was not usable and the customer must act. */
export const FAILED_STATUSES = new Set([
  'extract_failed',
  'upload_extract_failed',
  'extracted_match_failed',
  'needs_confirmed_history',
])

export function failureMessage(p: ProposalForm): string {
  if (p.status === 'needs_confirmed_history') return 'Finish and confirm your medical history first. Matching only uses a confirmed history.'
  if (p.status === 'extracted_match_failed') return 'We read the form, but could not check it against your history.'
  return p.extract_error || 'We could not read this form. Check that it is a proposal form and try again.'
}

/** Questions the customer sees. Skipped fields are stored for audit only. */
export function activeQuestions(p: ProposalForm): ProposalQuestion[] {
  return (p.questions || []).filter((q) => q.status !== 'skipped')
}

/** Needs the customer's words: no answer yet, or a suggestion waiting to be accepted. */
export function isOpen(q: ProposalQuestion): boolean {
  return q.status !== 'answered' || !(q.answer || '').trim()
}

export function sourceLabel(q: ProposalQuestion): string | null {
  if (q.status === 'needs_confirmation') return 'Please confirm'
  if (q.source === 'medical_history') return 'From your history'
  if (q.source === 'gap_fill' || q.source === 'gap_fill_interview' || q.source === 'customer_edit') return 'Your answer'
  return null
}

export function dotClass(q: ProposalQuestion): string {
  if (q.status === 'answered' && (q.answer || '').trim()) return 'ok'
  if (q.status === 'needs_confirmation') return 'ask'
  return 'open'
}
