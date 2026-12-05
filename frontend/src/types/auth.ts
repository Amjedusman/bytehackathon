export type User = {
  id: string
  email: string
  username: string
  name: string
  is_active: boolean
  created_at: string
  basic_details_completed: boolean
}

export type AuthResponse = {
  access_token: string
  refresh_token: string
  token_type: string
  user: User
}

export type RegisterPayload = {
  email: string
  password: string
  name: string
  username: string
}

export type LoginPayload = {
  email: string
  password: string
}
