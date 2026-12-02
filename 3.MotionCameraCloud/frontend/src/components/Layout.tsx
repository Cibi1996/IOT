import { useEffect } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router'
import { refreshSession } from '../api'
import { useLogout, useMe } from '../auth'
import { CameraIcon } from './Icons'

const navItems = [
  { to: '/', label: 'Dashboard', end: true },
  { to: '/photos', label: 'Photos' },
  { to: '/videos', label: 'Videos' },
  { to: '/live', label: 'Live' },
]
// Shown to admins only (the backend refuses these actions for viewers anyway)
const adminItems: { to: string; label: string; end?: boolean }[] = [
  { to: '/admin/users', label: 'Users' },
]

export default function Layout() {
  const { data: user } = useMe()
  const logout = useLogout()
  const navigate = useNavigate()

  // Images and videos load directly in the browser (not through api()), so keep
  // the 15-minute access cookie fresh while the app is open.
  useEffect(() => {
    const id = window.setInterval(() => void refreshSession(), 10 * 60 * 1000)
    return () => window.clearInterval(id)
  }, [])

  const onLogout = () =>
    logout.mutate(undefined, { onSettled: () => navigate('/login', { replace: true }) })

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-3 px-4 py-3">
          <NavLink to="/" className="flex items-center gap-2 font-semibold text-white">
            <CameraIcon className="size-6 text-emerald-400" />
            MotionCam
          </NavLink>

          <nav className="order-3 flex w-full gap-1 overflow-x-auto sm:order-none sm:w-auto">
            {[...navItems, ...(user?.role === 'admin' ? adminItems : [])].map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `rounded-md px-3 py-1.5 text-sm whitespace-nowrap ${
                    isActive ? 'bg-slate-800 text-white' : 'text-slate-400 hover:text-white'
                  }`
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>

          <div className="ml-auto flex items-center gap-3 text-sm">
            <NavLink to="/account" className="text-slate-300 hover:text-white">
              {user?.username}
              <span className="ml-2 rounded bg-slate-800 px-1.5 py-0.5 text-xs text-slate-400">
                {user?.role}
              </span>
            </NavLink>
            <button
              type="button"
              onClick={onLogout}
              disabled={logout.isPending}
              className="rounded-md border border-slate-700 px-3 py-1.5 text-slate-300 hover:border-slate-500 hover:text-white disabled:opacity-50"
            >
              {logout.isPending ? 'Signing out…' : 'Sign out'}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-8">
        <Outlet />
      </main>
    </div>
  )
}
