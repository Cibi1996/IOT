import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { PageHeader } from '../components/MediaStates'

type LiveStatus = {
  camera_connected: boolean
  streaming: boolean
  device: string | null
  viewers: number
}

const RECONNECT_EVERY_MS = 10 * 60 * 1000   // server ends a stream after 15 min

export default function LivePage() {
  const status = useQuery({
    queryKey: ['live', 'status'],
    queryFn: () => api<LiveStatus>('/api/live/status'),
    refetchInterval: 3000,
  })
  // Changing the key reconnects the stream (periodically, or after an error)
  const [attempt, setAttempt] = useState(0)
  const frameRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const id = window.setInterval(() => setAttempt((n) => n + 1), RECONNECT_EVERY_MS)
    return () => window.clearInterval(id)
  }, [])

  const s = status.data
  const overlay = !s
    ? 'Connecting…'
    : !s.camera_connected
      ? 'Camera offline. Check that motion_v1_live.py is running on the Pi.'
      : !s.streaming
        ? 'Starting live view…'
        : null

  return (
    <div>
      <PageHeader
        title="Live"
        subtitle={
          s?.device ? (
            <>
              Camera <span className="text-slate-300">{s.device}</span>
              {s.viewers > 0 && ` · ${s.viewers} watching`}
            </>
          ) : (
            'Real-time view from the camera.'
          )
        }
      />

      <div ref={frameRef} className="relative overflow-hidden rounded-2xl border border-slate-800 bg-black">
        {/* Opening this stream is what tells the camera to start sending */}
        <img
          key={attempt}
          src={`/api/live/stream.mjpg?c=${attempt}`}
          alt="Live camera view"
          onError={() => window.setTimeout(() => setAttempt((n) => n + 1), 3000)}
          className="aspect-[4/3] w-full object-contain"
        />

        {s?.streaming && (
          <span className="absolute top-3 left-3 flex items-center gap-1.5 rounded-md bg-black/60 px-2 py-1 text-xs font-semibold text-white">
            <span className="size-2 animate-pulse rounded-full bg-red-500" />
            LIVE
          </span>
        )}

        {overlay && (
          <div className="absolute inset-0 grid place-items-center bg-slate-950/80 p-6 text-center text-sm text-slate-300">
            {overlay}
          </div>
        )}
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-3 text-sm">
        <button
          type="button"
          onClick={() => frameRef.current?.requestFullscreen()}
          className="rounded-lg border border-slate-700 px-3 py-1.5 text-slate-300 hover:border-slate-500 hover:text-white"
        >
          Full screen
        </button>
        <p className="text-slate-500">
          The camera only sends video while this page is open.
        </p>
      </div>
    </div>
  )
}
