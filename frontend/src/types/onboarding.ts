export type Gender = 'male' | 'female' | 'other' | 'prefer_not_to_say'

export type BasicDetails = {
  date_of_birth: string
  gender: Gender
  completed: boolean
}

export type BasicDetailsPayload = {
  date_of_birth: string
  gender: Gender
}
