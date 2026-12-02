import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './api'
import type { User } from './auth'

export type Role = 'admin' | 'viewer'
export type AdminUser = User & { locked_until: string | null }

const USERS = ['users'] as const

export function useUsers() {
  return useQuery({ queryKey: USERS, queryFn: () => api<AdminUser[]>('/api/users') })
}

export function useCreateUser() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { username: string; password: string; role: Role }) =>
      api<AdminUser>('/api/users', { method: 'POST', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: USERS }),
  })
}

export type UserChanges = {
  role?: Role
  is_active?: boolean
  password?: string
  unlock?: boolean
}

export function useUpdateUser() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, changes }: { id: string; changes: UserChanges }) =>
      api<AdminUser>(`/api/users/${encodeURIComponent(id)}`, { method: 'PATCH', body: changes }),
    onSuccess: () => qc.invalidateQueries({ queryKey: USERS }),
  })
}

export function useDeleteUser() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      api<void>(`/api/users/${encodeURIComponent(id)}`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: USERS }),
  })
}

/** 16 random characters from a 64-symbol set (no look-alikes such as l/1, O/0). */
export function generatePassword(length = 16): string {
  const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789!@#$%&*'
  const random = new Uint32Array(length)
  crypto.getRandomValues(random) // 2^32 is a multiple of 64, so no bias
  return Array.from(random, (n) => chars[n % chars.length]).join('')
}

export const isLocked = (u: AdminUser) =>
  u.locked_until !== null && new Date(u.locked_until) > new Date()
