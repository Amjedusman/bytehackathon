import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import * as authApi from '../../api/endpoints/auth'
import { clearTokens, getRefreshToken } from '../../api/client'
import type { LoginPayload, RegisterPayload, User } from '../../types/auth'

type AuthContextValue = {
  user: User | null
  loading: boolean
  login: (payload: LoginPayload) => Promise<void>
  register: (payload: RegisterPayload) => Promise<void>
  logout: () => Promise<void>
  refreshMe: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  const refreshMe = async () => {
    const me = await authApi.me()
    setUser(me)
  }

  useEffect(() => {
    const init = async () => {
      if (!getRefreshToken()) {
        setLoading(false)
        return
      }
      try {
        await refreshMe()
      } catch {
        clearTokens()
        setUser(null)
      } finally {
        setLoading(false)
      }
    }
    void init()
  }, [])

  const login = async (payload: LoginPayload) => {
    const res = await authApi.login(payload)
    setUser(res.user)
  }

  const register = async (payload: RegisterPayload) => {
    const res = await authApi.register(payload)
    setUser(res.user)
  }

  const logout = async () => {
    try {
      await authApi.logout()
    } finally {
      setUser(null)
    }
  }

  const value = useMemo(() => ({ user, loading, login, register, logout, refreshMe }), [user, loading])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
