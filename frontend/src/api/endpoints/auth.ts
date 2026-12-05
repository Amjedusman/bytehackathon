import { apiRequest, clearTokens, getRefreshToken, setTokens } from '../client'
import type { AuthResponse, LoginPayload, RegisterPayload, User } from '../../types/auth'

export async function register(payload: RegisterPayload): Promise<AuthResponse> {
  const res = await apiRequest<AuthResponse>('/api/auth/register', {
    method: 'POST',
    body: payload,
    auth: false,
  })
  setTokens(res.access_token, res.refresh_token)
  return res
}

export async function login(payload: LoginPayload): Promise<AuthResponse> {
  const res = await apiRequest<AuthResponse>('/api/auth/login', {
    method: 'POST',
    body: payload,
    auth: false,
  })
  setTokens(res.access_token, res.refresh_token)
  return res
}

export async function logout(): Promise<void> {
  const refresh = getRefreshToken()
  try {
    if (refresh) {
      await apiRequest('/api/auth/logout', {
        method: 'POST',
        body: { refresh_token: refresh },
        auth: true,
        retry: false,
      })
    }
  } finally {
    clearTokens()
  }
}

export async function me(): Promise<User> {
  return apiRequest<User>('/api/auth/me', { method: 'GET', auth: true })
}
