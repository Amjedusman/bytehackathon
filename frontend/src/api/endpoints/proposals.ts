import { apiRequest, getAccessToken, getRefreshToken, clearTokens, setTokens } from '../client'
import type { AuthResponse } from '../../types/auth'
import type { GapFillNext, ProposalForm } from '../../types/proposal'

async function refreshAccessToken(): Promise<string | null> {
  const refreshToken = getRefreshToken()
  if (!refreshToken) return null
  const res = await fetch('/api/auth/refresh', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh_token: refreshToken }),
  })
  const body = (await res.json().catch(() => null)) as AuthResponse | null
  if (!res.ok || !body?.access_token || !body?.refresh_token) {
    clearTokens()
    return null
  }
  setTokens(body.access_token, body.refresh_token)
  return body.access_token
}

async function multipart(path: string, form: FormData): Promise<any> {
  const makeRequest = async (token: string | null) => {
    const headers: Record<string, string> = {}
    if (token) headers['Authorization'] = `Bearer ${token}`
    return fetch(path, { method: 'POST', headers, body: form })
  }
  let res = await makeRequest(getAccessToken())
  if (res.status === 401) {
    const t = await refreshAccessToken()
    if (t) res = await makeRequest(t)
  }
  const text = await res.text()
  const data = text ? JSON.parse(text) : null
  if (!res.ok) throw new Error((data && (data.detail || data.message)) || `Request failed (${res.status})`)
  return data
}

export async function uploadProposal(file: File): Promise<ProposalForm> {
  const form = new FormData()
  form.append('file', file)
  return multipart('/api/proposals/upload', form)
}

export async function getProposal(id: string): Promise<ProposalForm> {
  return apiRequest<ProposalForm>(`/api/proposals/${id}`)
}

export async function extractProposal(id: string): Promise<ProposalForm> {
  return apiRequest<ProposalForm>(`/api/proposals/${id}/extract`, { method: 'POST' })
}

export async function matchProposal(id: string): Promise<ProposalForm> {
  return apiRequest<ProposalForm>(`/api/proposals/${id}/match`, { method: 'POST' })
}

export async function nextGapFill(id: string): Promise<GapFillNext> {
  return apiRequest<GapFillNext>(`/api/proposals/${id}/gap-fill/next`)
}

export async function answerGapFill(id: string, proposalQuestionId: string, answerText: string): Promise<GapFillNext> {
  const form = new FormData()
  form.append('proposal_question_id', proposalQuestionId)
  form.append('answer_text', answerText)
  return multipart(`/api/proposals/${id}/gap-fill/answer`, form)
}

export async function editQuestionAnswer(id: string, proposalQuestionId: string, answerText: string): Promise<ProposalForm> {
  const form = new FormData()
  form.append('answer_text', answerText)
  return multipart(`/api/proposals/${id}/questions/${encodeURIComponent(proposalQuestionId)}/answer`, form)
}

export async function confirmProposal(id: string): Promise<ProposalForm> {
  return apiRequest<ProposalForm>(`/api/proposals/${id}/confirm`, { method: 'POST' })
}

export async function getCurrentProposal(): Promise<ProposalForm | null> {
  return apiRequest<ProposalForm | null>('/api/proposals/current')
}
