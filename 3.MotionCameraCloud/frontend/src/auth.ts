import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './api'

export type User = {
  id: string
  username: string
  role: 'admin' | 'viewer'
  is_active: boolean
  created_at: string
  last_login_at: string | null
}

const ME = ['me'] as const

export function useMe() {
  return useQuery({
    queryKey: ME,
    queryFn: () => api<User>('/api/auth/me'),
    retry: false,
    staleTime: 60_000,
  })
}

export function useLogin() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { username: string; password: string }) =>
      api<User>('/api/auth/login', { method: 'POST', body }),
    onSuccess: (user) => qc.setQueryData(ME, user),
  })
}

export function useLogout() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<void>('/api/auth/logout', { method: 'POST' }),
    // Forget everything cached for this user, even if the request failed
    onSettled: () => qc.removeQueries(),
  })
}

export function useChangePassword() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { current_password: string; new_password: string }) =>
      api<void>('/api/auth/change-password', { method: 'POST', body }),
    onSuccess: () => qc.removeQueries(),
  })
}

/** Only allow redirects to paths inside this app (blocks open redirects). */
export function safeRedirect(target: unknown): string {
  if (typeof target !== 'string') return '/'
  if (!target.startsWith('/') || target.startsWith('//') || target.startsWith('/\\')) return '/'
  if (target.startsWith('/login')) return '/'
  return target
}
