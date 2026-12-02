import { useEffect, useState, type FormEvent } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router'
import { safeRedirect, useLogin, useMe } from '../auth'
import { CameraIcon, LockIcon } from '../components/Icons'

export default function LoginPage() {
  const me = useMe()
  const login = useLogin()
  const navigate = useNavigate()
  const location = useLocation()
  const state = location.state as { from?: string; notice?: string } | null
  const target = safeRedirect(state?.from)

  // The API docs are served by the backend, not this app: after sign-in, load
  // them as a full page. Only this exact path is accepted (no open redirect).
  const docsNext = new URLSearchParams(location.search).get('next') === '/api/docs' ? '/api/docs' : null

  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')

  useEffect(() => {
    if (me.data && docsNext) window.location.replace(docsNext)
  }, [me.data, docsNext])

  if (me.data) {
    return docsNext ? (
      <p className="grid min-h-screen place-items-center text-slate-400">Opening API docs…</p>
    ) : (
      <Navigate to={target} replace />
    )
  }

  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    login.mutate(
      { username: username.trim(), password },
      {
        onSuccess: () =>
          docsNext ? window.location.assign(docsNext) : navigate(target, { replace: true }),
        onError: () => setPassword(''),
      },
    )
  }

  return (
    <div className="grid min-h-screen place-items-center px-4">
      <div className="w-full max-w-sm">
        <div className="mb-8 flex flex-col items-center gap-3 text-center">
          <div className="grid size-14 place-items-center rounded-2xl bg-emerald-500/10 text-emerald-400">
            <CameraIcon className="size-8" />
          </div>
          <h1 className="text-2xl font-semibold">MotionCam</h1>
          <p className="text-sm text-slate-400">Sign in to view your camera</p>
        </div>

        <form
          onSubmit={onSubmit}
          className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900 p-6 shadow-xl"
        >
          {state?.notice && (
            <p className="rounded-md bg-emerald-500/10 px-3 py-2 text-sm text-emerald-300" role="status">
              {state.notice}
            </p>
          )}

          <label className="block">
            <span className="mb-1 block text-sm text-slate-300">Username</span>
            <input
              name="username"
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              required
              minLength={3}
              maxLength={32}
              pattern="[A-Za-z0-9_.\-]{3,32}"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 outline-none focus:border-emerald-500"
            />
          </label>

          <label className="block">
            <span className="mb-1 block text-sm text-slate-300">Password</span>
            <input
              name="password"
              type="password"
              autoComplete="current-password"
              required
              maxLength={128}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 outline-none focus:border-emerald-500"
            />
          </label>

          {login.isError && (
            <p className="rounded-md bg-red-500/10 px-3 py-2 text-sm text-red-300" role="alert">
              {login.error.message}
            </p>
          )}

          <button
            type="submit"
            disabled={login.isPending}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-emerald-500 px-4 py-2 font-medium text-slate-950 hover:bg-emerald-400 disabled:opacity-60"
          >
            <LockIcon />
            {login.isPending ? 'Signing in…' : 'Sign in'}
          </button>
        </form>

        <p className="mt-6 text-center text-xs text-slate-500">
          Accounts are created by an administrator.
        </p>
      </div>
    </div>
  )
}
