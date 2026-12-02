import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { useChangePassword, useMe } from '../auth'

const input =
  'w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 outline-none focus:border-emerald-500'

export default function AccountPage() {
  const { data: user } = useMe()
  const change = useChangePassword()
  const navigate = useNavigate()

  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const mismatch = confirm.length > 0 && next !== confirm

  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    if (next !== confirm) return
    change.mutate(
      { current_password: current, new_password: next },
      {
        // The backend signs out every session after a password change
        onSuccess: () =>
          navigate('/login', {
            replace: true,
            state: { notice: 'Password changed. Please sign in with your new password.' },
          }),
      },
    )
  }

  return (
    <div className="max-w-md">
      <h1 className="text-2xl font-semibold">Account</h1>
      <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
        <dt className="text-slate-400">Username</dt>
        <dd>{user?.username}</dd>
        <dt className="text-slate-400">Role</dt>
        <dd>{user?.role}</dd>
        <dt className="text-slate-400">Last sign-in</dt>
        <dd>{user?.last_login_at ? new Date(user.last_login_at).toLocaleString() : '—'}</dd>
      </dl>

      <form onSubmit={onSubmit} className="mt-8 space-y-4 rounded-2xl border border-slate-800 bg-slate-900 p-6">
        <h2 className="font-medium">Change password</h2>
        <label className="block">
          <span className="mb-1 block text-sm text-slate-300">Current password</span>
          <input type="password" autoComplete="current-password" required maxLength={128}
            value={current} onChange={(e) => setCurrent(e.target.value)} className={input} />
        </label>
        <label className="block">
          <span className="mb-1 block text-sm text-slate-300">New password (12+ characters)</span>
          <input type="password" autoComplete="new-password" required minLength={12} maxLength={128}
            value={next} onChange={(e) => setNext(e.target.value)} className={input} />
        </label>
        <label className="block">
          <span className="mb-1 block text-sm text-slate-300">Repeat new password</span>
          <input type="password" autoComplete="new-password" required minLength={12} maxLength={128}
            value={confirm} onChange={(e) => setConfirm(e.target.value)} className={input}
            aria-invalid={mismatch} />
        </label>

        {mismatch && <p className="text-sm text-amber-300">Passwords don't match.</p>}
        {change.isError && (
          <p className="rounded-md bg-red-500/10 px-3 py-2 text-sm text-red-300" role="alert">
            {change.error.message}
          </p>
        )}

        <p className="text-xs text-slate-500">Changing your password signs you out on every device.</p>
        <button type="submit" disabled={change.isPending || mismatch}
          className="rounded-lg bg-emerald-500 px-4 py-2 font-medium text-slate-950 hover:bg-emerald-400 disabled:opacity-60">
          {change.isPending ? 'Saving…' : 'Change password'}
        </button>
      </form>
    </div>
  )
}
