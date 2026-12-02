import type { ReactNode } from 'react'

export function PageHeader({ title, subtitle }: { title: string; subtitle?: ReactNode }) {
  return (
    <div className="mb-6">
      <h1 className="text-2xl font-semibold">{title}</h1>
      {subtitle && <p className="mt-1 text-sm text-slate-400">{subtitle}</p>}
    </div>
  )
}

export function EmptyState({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-2xl border border-dashed border-slate-700 p-10 text-center text-slate-400">
      {children}
    </div>
  )
}

export function ErrorState({ message }: { message: string }) {
  return (
    <p className="rounded-lg bg-red-500/10 px-4 py-3 text-sm text-red-300" role="alert">
      {message}
    </p>
  )
}

export function LoadMore({
  hasNext,
  loading,
  onClick,
}: {
  hasNext: boolean
  loading: boolean
  onClick: () => void
}) {
  if (!hasNext) return null
  return (
    <div className="mt-8 text-center">
      <button
        type="button"
        onClick={onClick}
        disabled={loading}
        className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300 hover:border-slate-500 disabled:opacity-50"
      >
        {loading ? 'Loading…' : 'Load more'}
      </button>
    </div>
  )
}

export const buttonSecondary =
  'rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-300 hover:border-slate-500 hover:text-white'
export const buttonDanger =
  'rounded-lg border border-red-500/40 px-3 py-1.5 text-sm text-red-300 hover:bg-red-500/10 disabled:opacity-50'
