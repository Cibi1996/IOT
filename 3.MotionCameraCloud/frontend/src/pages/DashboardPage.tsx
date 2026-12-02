import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { useMe } from '../auth'
import { LiveIcon, PhotoIcon, VideoIcon } from '../components/Icons'
import { formatDateTime, useMediaSummary } from '../media'

const options: { to: string; title: string; text: string; icon: ReactNode; accent: string }[] = [
  {
    to: '/photos',
    title: 'Photos',
    text: 'Snapshots taken when motion was detected.',
    icon: <PhotoIcon className="size-8" />,
    accent: 'text-sky-400 bg-sky-500/10',
  },
  {
    to: '/videos',
    title: 'Videos',
    text: 'Motion clips, including the 3 seconds before.',
    icon: <VideoIcon className="size-8" />,
    accent: 'text-violet-400 bg-violet-500/10',
  },
  {
    to: '/live',
    title: 'Live',
    text: 'Watch the camera in real time.',
    icon: <LiveIcon className="size-8" />,
    accent: 'text-rose-400 bg-rose-500/10',
  },
]

export default function DashboardPage() {
  const { data: user } = useMe()
  const { data: summary } = useMediaSummary()
  const counts: Record<string, string | undefined> = {
    '/photos': summary ? `${summary.photos} photos` : undefined,
    '/videos': summary ? `${summary.videos} videos` : undefined,
  }

  return (
    <div>
      <h1 className="text-2xl font-semibold">Welcome, {user?.username}</h1>
      <p className="mt-1 text-slate-400">
        Choose what you want to see.
        {summary?.last_event_at && (
          <span className="ml-1">Last motion: {formatDateTime(summary.last_event_at)}.</span>
        )}
      </p>

      <div className="mt-8 grid gap-4 sm:grid-cols-3">
        {options.map((o) => (
          <Link
            key={o.to}
            to={o.to}
            className="group rounded-2xl border border-slate-800 bg-slate-900 p-6 transition hover:border-slate-600 hover:bg-slate-800/60"
          >
            <div className={`mb-4 grid size-14 place-items-center rounded-xl ${o.accent}`}>{o.icon}</div>
            <h2 className="text-lg font-medium text-white">{o.title}</h2>
            <p className="mt-1 text-sm text-slate-400">{o.text}</p>
            {counts[o.to] && <p className="mt-3 text-sm font-medium text-slate-200">{counts[o.to]}</p>}
          </Link>
        ))}
      </div>
    </div>
  )
}
