import type { ReactNode } from 'react'
import { Navigate } from 'react-router'
import { useMe } from '../auth'

/** Hides admin pages from viewers. (The backend enforces this too: every
 *  admin endpoint returns 403 for non-admins, so this is only for the UI.) */
export default function RequireAdmin({ children }: { children: ReactNode }) {
  const { data: user } = useMe()
  if (user?.role !== 'admin') return <Navigate to="/" replace />
  return <>{children}</>
}
