import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './api'

export type MediaKind = 'photo' | 'video'

export type Media = {
  id: string
  kind: MediaKind
  status: 'processing' | 'ready' | 'failed'
  captured_at: string
  size_bytes: number
  duration_seconds: number | null
  device_name: string
  event_id: string
  url: string
  poster_url: string | null
}

type MediaPage = { items: Media[]; next_before: string | null }
export type MediaSummary = { photos: number; videos: number; last_event_at: string | null }

export function useMediaList(kind: MediaKind) {
  return useInfiniteQuery({
    queryKey: ['media', kind],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => {
      const params = new URLSearchParams({ kind, limit: '24' })
      if (pageParam) params.set('before', pageParam)
      return api<MediaPage>(`/api/media?${params}`)
    },
    getNextPageParam: (last) => last.next_before,
    // Keep checking while a video is still being converted
    refetchInterval: (query) =>
      query.state.data?.pages.some((p) => p.items.some((m) => m.status === 'processing'))
        ? 3000
        : false,
  })
}

export function useMediaSummary() {
  return useQuery({
    queryKey: ['media', 'summary'],
    queryFn: () => api<MediaSummary>('/api/media/summary'),
  })
}

export function useDeleteMedia() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<void>(`/api/media/${encodeURIComponent(id)}`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['media'] }),
  })
}

// ---------- formatting ----------
export const formatDateTime = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'medium' })

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`
  if (n < 1024 ** 2) return `${(n / 1024).toFixed(0)} KB`
  if (n < 1024 ** 3) return `${(n / 1024 ** 2).toFixed(1)} MB`
  return `${(n / 1024 ** 3).toFixed(2)} GB`
}

export function formatDuration(s: number | null): string {
  if (s == null) return ''
  const total = Math.round(s)
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`
}
