import { useMe } from '../auth'
import {
  buttonDanger,
  buttonSecondary,
  EmptyState,
  ErrorState,
  LoadMore,
  PageHeader,
} from '../components/MediaStates'
import {
  formatBytes,
  formatDateTime,
  formatDuration,
  useDeleteMedia,
  useMediaList,
  type Media,
} from '../media'

export default function VideosPage() {
  const list = useMediaList('video')
  const videos = list.data?.pages.flatMap((p) => p.items) ?? []

  return (
    <div>
      <PageHeader
        title="Videos"
        subtitle="Motion clips, including the few seconds before motion started. Newest first."
      />

      {list.isPending && <p className="text-slate-400">Loading videos…</p>}
      {list.isError && <ErrorState message={list.error.message} />}
      {list.isSuccess && videos.length === 0 && (
        <EmptyState>No videos yet. They appear here when the camera detects motion.</EmptyState>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        {videos.map((v) => (
          <VideoCard key={v.id} video={v} />
        ))}
      </div>

      <LoadMore
        hasNext={list.hasNextPage}
        loading={list.isFetchingNextPage}
        onClick={() => list.fetchNextPage()}
      />
    </div>
  )
}

function VideoCard({ video }: { video: Media }) {
  const { data: user } = useMe()
  const del = useDeleteMedia()

  const onDelete = () => {
    if (!window.confirm('Delete this video permanently? This cannot be undone.')) return
    del.mutate(video.id)
  }

  return (
    <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900">
      {video.status === 'ready' ? (
        <video
          src={video.url}
          poster={video.poster_url ?? undefined}
          controls
          preload="none"
          playsInline
          className="aspect-video w-full bg-black"
        />
      ) : (
        <div className="grid aspect-video place-items-center bg-black text-sm text-slate-400">
          {video.status === 'processing' ? 'Preparing video…' : 'This video could not be processed.'}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2 px-4 py-3 text-sm">
        <div className="mr-auto">
          <div className="text-slate-200">{formatDateTime(video.captured_at)}</div>
          <div className="text-xs text-slate-500">
            {video.device_name}
            {video.duration_seconds != null && ` · ${formatDuration(video.duration_seconds)}`}
            {` · ${formatBytes(video.size_bytes)}`}
          </div>
        </div>
        {video.status === 'ready' && (
          <a href={`${video.url}?download=1`} className={buttonSecondary}>
            Download
          </a>
        )}
        {user?.role === 'admin' && (
          <button type="button" onClick={onDelete} disabled={del.isPending} className={buttonDanger}>
            {del.isPending ? 'Deleting…' : 'Delete'}
          </button>
        )}
      </div>
      {del.isError && <div className="px-4 pb-3"><ErrorState message={del.error.message} /></div>}
    </div>
  )
}
