import { useEffect, useState } from 'react'
import { useMe } from '../auth'
import {
  buttonDanger,
  buttonSecondary,
  EmptyState,
  ErrorState,
  LoadMore,
  PageHeader,
} from '../components/MediaStates'
import { formatBytes, formatDateTime, useDeleteMedia, useMediaList, type Media } from '../media'

export default function PhotosPage() {
  const list = useMediaList('photo')
  const [open, setOpen] = useState<Media | null>(null)
  const photos = list.data?.pages.flatMap((p) => p.items) ?? []

  return (
    <div>
      <PageHeader title="Photos" subtitle="Snapshots taken when motion was detected. Newest first." />

      {list.isPending && <p className="text-slate-400">Loading photos…</p>}
      {list.isError && <ErrorState message={list.error.message} />}
      {list.isSuccess && photos.length === 0 && (
        <EmptyState>No photos yet. They appear here when the camera detects motion.</EmptyState>
      )}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
        {photos.map((p) => (
          <button
            key={p.id}
            type="button"
            onClick={() => setOpen(p)}
            className="group overflow-hidden rounded-xl border border-slate-800 bg-slate-900 text-left hover:border-slate-600"
          >
            <img
              src={p.url}
              alt={`Motion at ${formatDateTime(p.captured_at)}`}
              loading="lazy"
              className="aspect-video w-full object-cover transition group-hover:opacity-90"
            />
            <div className="px-3 py-2 text-xs text-slate-400">{formatDateTime(p.captured_at)}</div>
          </button>
        ))}
      </div>

      <LoadMore
        hasNext={list.hasNextPage}
        loading={list.isFetchingNextPage}
        onClick={() => list.fetchNextPage()}
      />

      {open && <PhotoViewer photo={open} onClose={() => setOpen(null)} />}
    </div>
  )
}

function PhotoViewer({ photo, onClose }: { photo: Media; onClose: () => void }) {
  const { data: user } = useMe()
  const del = useDeleteMedia()

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const onDelete = () => {
    if (!window.confirm('Delete this photo permanently? This cannot be undone.')) return
    del.mutate(photo.id, { onSuccess: onClose })
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Photo"
      onClick={onClose}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 p-4"
    >
      <div onClick={(e) => e.stopPropagation()} className="w-full max-w-5xl">
        <img src={photo.url} alt="" className="max-h-[75vh] w-full rounded-lg object-contain" />
        <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
          <div className="mr-auto text-slate-300">
            {formatDateTime(photo.captured_at)}
            <span className="ml-3 text-slate-500">
              {photo.device_name} · {formatBytes(photo.size_bytes)}
            </span>
          </div>
          <a href={`${photo.url}?download=1`} className={buttonSecondary}>
            Download
          </a>
          {user?.role === 'admin' && (
            <button type="button" onClick={onDelete} disabled={del.isPending} className={buttonDanger}>
              {del.isPending ? 'Deleting…' : 'Delete'}
            </button>
          )}
          <button type="button" onClick={onClose} className={buttonSecondary}>
            Close
          </button>
        </div>
        {del.isError && <div className="mt-2"><ErrorState message={del.error.message} /></div>}
      </div>
    </div>
  )
}
