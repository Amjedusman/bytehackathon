import { apiRequest } from '../client'
import type { BasicDetails, BasicDetailsPayload } from '../../types/onboarding'

export async function getBasicDetails(): Promise<BasicDetails> {
  return apiRequest<BasicDetails>('/api/onboarding/basic-details', { method: 'GET' })
}

export async function saveBasicDetails(payload: BasicDetailsPayload): Promise<BasicDetails> {
  return apiRequest<BasicDetails>('/api/onboarding/basic-details', {
    method: 'PUT',
    body: payload,
  })
}
