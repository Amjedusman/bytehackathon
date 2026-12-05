import { apiRequest, getAccessToken, getRefreshToken, clearTokens, setTokens } from '../client'
import type { InterviewQuestion, InterviewSessionState, InterviewSummaryResponse } from '../../types/interview'
import type { AuthResponse } from '../../types/auth'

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

export async function startInterview(): Promise<InterviewQuestion> {
  return apiRequest<InterviewQuestion>('/api/interview/start', { method: 'POST' })
}

export async function getInterview(sessionId: string): Promise<InterviewSessionState> {
  return apiRequest<InterviewSessionState>(`/api/interview/${sessionId}`)
}

export async function answerInterview(params: {
  sessionId: string
  turnId: string
  answerText?: string
  image?: File | null
}): Promise<InterviewQuestion> {
  const form = new FormData()
  form.append('turn_id', params.turnId)
  if (params.answerText !== undefined) form.append('answer_text', params.answerText)
  if (params.image) form.append('image', params.image)

  const makeRequest = async (token: string | null) => {
    const headers: Record<string, string> = {}
    if (token) headers['Authorization'] = `Bearer ${token}`
    return fetch(`/api/interview/${params.sessionId}/answer`, {
      method: 'POST',
      headers,
      body: form,
    })
  }

  let res = await makeRequest(getAccessToken())
  if (res.status === 401) {
    const newToken = await refreshAccessToken()
    if (newToken) res = await makeRequest(newToken)
  }

  const text = await res.text()
  const data = text ? JSON.parse(text) : null
  if (!res.ok) {
    const msg = data?.detail || `Request failed (${res.status})`
    throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg))
  }
  return data as InterviewQuestion
}

export async function generateSummary(sessionId: string): Promise<InterviewSummaryResponse> {
  return apiRequest<InterviewSummaryResponse>(`/api/interview/${sessionId}/summary`, { method: 'POST' })
}

export async function getSummary(sessionId: string): Promise<InterviewSummaryResponse> {
  return apiRequest<InterviewSummaryResponse>(`/api/interview/${sessionId}/summary`)
}

export async function confirmSummary(sessionId: string): Promise<{ session_id: string; status: string; confirmed_by_user: boolean }> {
  return apiRequest(`/api/interview/${sessionId}/confirm-summary`, { method: 'POST' })
}
