import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from '../features/auth/AuthContext'
import { LoginPage } from '../pages/LoginPage'
import { RegisterPage } from '../pages/RegisterPage'
import { JourneyPage } from '../features/journey/JourneyPage'
import { BasicDetailsModal } from '../features/onboarding/BasicDetailsModal'
import type { ReactNode } from 'react'

function ProtectedRoute({ children }: { children: ReactNode }) {
  const { user, loading, refreshMe } = useAuth()
  if (loading) return <div className="centered muted">Loading...</div>
  if (!user) return <Navigate to="/login" replace />

  return (
    <>
      {children}
      {!user.basic_details_completed && <BasicDetailsModal onCompleted={refreshMe} />}
    </>
  )
}

function PublicOnlyRoute({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <div className="centered muted">Loading...</div>
  if (user) return <Navigate to="/" replace />
  return <>{children}</>
}

function AppRoutes() {
  return (
    <Routes>
      <Route
        path="/login"
        element={
          <PublicOnlyRoute>
            <LoginPage />
          </PublicOnlyRoute>
        }
      />
      <Route
        path="/register"
        element={
          <PublicOnlyRoute>
            <RegisterPage />
          </PublicOnlyRoute>
        }
      />
      {/* One journey: interview, summary, form, review. The old pages are folded into it. */}
      <Route
        path="/"
        element={
          <ProtectedRoute>
            <JourneyPage />
          </ProtectedRoute>
        }
      />
      <Route path="/interview" element={<Navigate to="/" replace />} />
      <Route path="/proposal" element={<Navigate to="/" replace />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </AuthProvider>
  )
}
