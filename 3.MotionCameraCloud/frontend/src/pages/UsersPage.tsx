import { useState, type FormEvent } from 'react'
import { useMe } from '../auth'
import { buttonDanger, buttonSecondary, ErrorState, PageHeader } from '../components/MediaStates'
import { formatDateTime } from '../media'
import {
  generatePassword,
  isLocked,
  useCreateUser,
  useDeleteUser,
  useUpdateUser,
  useUsers,
  type AdminUser,
  type Role,
} from '../users'

const input =
  'w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 outline-none focus:border-emerald-500'
const buttonPrimary =
  'rounded-lg bg-emerald-500 px-4 py-2 font-medium text-slate-950 hover:bg-emerald-400 disabled:opacity-60'

const ROLE_HELP: Record<Role, string> = {
  admin: 'Everything a viewer can do, plus manage users and delete photos and videos.',
  viewer: 'Can view photos, videos and the live stream. Cannot delete or manage users.',
}

export default function UsersPage() {
  const users = useUsers()
  const update = useUpdateUser()
  const del = useDeleteUser()
  const actionError = update.error ?? del.error

  return (
    <div>
      <PageHeader
        title="Users"
        subtitle={
          <>
            Create accounts and choose what each person can do. There is no public sign-up.
            {import.meta.env.DEV && (
              <>
                {' '}
                <a href="/api/docs" target="_blank" rel="noopener noreferrer" className="text-emerald-400 hover:underline">
                  Open API docs ↗
                </a>
              </>
            )}
          </>
        }
      />

      <CreateUserForm />

      <h2 className="mt-10 mb-3 font-medium">All users</h2>
      {users.isPending && <p className="text-slate-400">Loading users…</p>}
      {users.isError && <ErrorState message={users.error.message} />}
      {actionError && (
        <div className="mb-3">
          <ErrorState message={actionError.message} />
        </div>
      )}

      <div className="space-y-3">
        {users.data?.map((u) => (
          <UserRow key={u.id} user={u} update={update} del={del} />
        ))}
      </div>
    </div>
  )
}

function CreateUserForm() {
  const create = useCreateUser()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState<Role>('viewer')
  const [show, setShow] = useState(false)
  const [created, setCreated] = useState<string | null>(null)

  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    setCreated(null)
    create.mutate(
      { username: username.trim(), password, role },
      {
        onSuccess: (u) => {
          setCreated(`${u.username} (${u.role})`)
          setUsername('')
          setPassword('')
          setRole('viewer')
          setShow(false)
        },
      },
    )
  }

  return (
    <form onSubmit={onSubmit} className="rounded-2xl border border-slate-800 bg-slate-900 p-6">
      <h2 className="mb-4 font-medium">Add a user</h2>
      <div className="grid gap-4 md:grid-cols-3">
        <label className="block">
          <span className="mb-1 block text-sm text-slate-300">Username</span>
          <input
            required minLength={3} maxLength={32} pattern="[A-Za-z0-9_.\-]{3,32}"
            autoComplete="off" autoCapitalize="none" spellCheck={false}
            value={username} onChange={(e) => setUsername(e.target.value)} className={input}
          />
          <span className="mt-1 block text-xs text-slate-500">3–32 letters, digits, _ . -</span>
        </label>

        <label className="block">
          <span className="mb-1 block text-sm text-slate-300">Password</span>
          <div className="flex gap-2">
            <input
              type={show ? 'text' : 'password'} required minLength={12} maxLength={128}
              autoComplete="new-password"
              value={password} onChange={(e) => setPassword(e.target.value)} className={input}
            />
            <button type="button" onClick={() => setShow((s) => !s)} className={buttonSecondary}>
              {show ? 'Hide' : 'Show'}
            </button>
          </div>
          <button
            type="button"
            onClick={() => { setPassword(generatePassword()); setShow(true) }}
            className="mt-1 text-xs text-emerald-400 hover:underline"
          >
            Generate a strong password
          </button>
        </label>

        <label className="block">
          <span className="mb-1 block text-sm text-slate-300">Role</span>
          <select value={role} onChange={(e) => setRole(e.target.value as Role)} className={input}>
            <option value="viewer">Viewer</option>
            <option value="admin">Admin</option>
          </select>
          <span className="mt-1 block text-xs text-slate-500">{ROLE_HELP[role]}</span>
        </label>
      </div>

      {create.isError && <div className="mt-4"><ErrorState message={create.error.message} /></div>}
      {created && (
        <p className="mt-4 rounded-md bg-emerald-500/10 px-3 py-2 text-sm text-emerald-300" role="status">
          Created {created}. Share the password with them privately; they can change it on their Account page.
        </p>
      )}

      <div className="mt-4">
        <button type="submit" disabled={create.isPending} className={buttonPrimary}>
          {create.isPending ? 'Creating…' : 'Create user'}
        </button>
      </div>
    </form>
  )
}

type UpdateMutation = ReturnType<typeof useUpdateUser>
type DeleteMutation = ReturnType<typeof useDeleteUser>

function UserRow({ user, update, del }: { user: AdminUser; update: UpdateMutation; del: DeleteMutation }) {
  const { data: me } = useMe()
  const isSelf = me?.id === user.id
  const locked = isLocked(user)
  const [resetting, setResetting] = useState(false)
  const busy = update.isPending || del.isPending

  const change = (changes: Parameters<UpdateMutation['mutate']>[0]['changes']) =>
    update.mutate({ id: user.id, changes })

  const onToggleActive = () => {
    const verb = user.is_active ? 'Disable' : 'Enable'
    const note = user.is_active ? ' They will be signed out everywhere immediately.' : ''
    if (window.confirm(`${verb} ${user.username}?${note}`)) change({ is_active: !user.is_active })
  }

  const onDelete = () => {
    if (window.confirm(`Delete ${user.username} permanently? This cannot be undone.`)) del.mutate(user.id)
  }

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900 p-4">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
        <div className="mr-auto min-w-40">
          <div className="font-medium text-white">
            {user.username}
            {isSelf && <span className="ml-2 rounded bg-slate-800 px-1.5 py-0.5 text-xs text-slate-400">you</span>}
          </div>
          <div className="text-xs text-slate-500">
            Last sign-in: {user.last_login_at ? formatDateTime(user.last_login_at) : 'never'}
          </div>
        </div>

        <StatusBadge user={user} locked={locked} />

        <select
          aria-label={`Role for ${user.username}`}
          value={user.role}
          disabled={isSelf || busy}
          title={isSelf ? 'You cannot change your own role' : undefined}
          onChange={(e) => {
            const role = e.target.value as Role
            if (window.confirm(`Change ${user.username} to ${role}?`)) change({ role })
          }}
          className="rounded-lg border border-slate-700 bg-slate-950 px-2 py-1.5 text-sm disabled:opacity-50"
        >
          <option value="viewer">Viewer</option>
          <option value="admin">Admin</option>
        </select>

        <div className="flex flex-wrap gap-2">
          {locked && (
            <button type="button" disabled={busy} onClick={() => change({ unlock: true })} className={buttonSecondary}>
              Unlock
            </button>
          )}
          <button type="button" disabled={busy} onClick={() => setResetting((r) => !r)} className={buttonSecondary}>
            Reset password
          </button>
          {!isSelf && (
            <>
              <button type="button" disabled={busy} onClick={onToggleActive} className={buttonSecondary}>
                {user.is_active ? 'Disable' : 'Enable'}
              </button>
              <button type="button" disabled={busy} onClick={onDelete} className={buttonDanger}>
                Delete
              </button>
            </>
          )}
        </div>
      </div>

      {resetting && (
        <ResetPassword
          user={user}
          isSelf={isSelf}
          onDone={() => setResetting(false)}
          update={update}
        />
      )}
    </div>
  )
}

function StatusBadge({ user, locked }: { user: AdminUser; locked: boolean }) {
  if (!user.is_active)
    return <span className="rounded-md bg-slate-700/50 px-2 py-0.5 text-xs text-slate-300">Disabled</span>
  if (locked)
    return (
      <span className="rounded-md bg-amber-500/15 px-2 py-0.5 text-xs text-amber-300" title={`Until ${formatDateTime(user.locked_until!)}`}>
        Locked
      </span>
    )
  return <span className="rounded-md bg-emerald-500/15 px-2 py-0.5 text-xs text-emerald-300">Active</span>
}

function ResetPassword({
  user,
  isSelf,
  onDone,
  update,
}: {
  user: AdminUser
  isSelf: boolean
  onDone: () => void
  update: UpdateMutation
}) {
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)

  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    update.mutate({ id: user.id, changes: { password } }, { onSuccess: onDone })
  }

  return (
    <form onSubmit={onSubmit} className="mt-4 border-t border-slate-800 pt-4">
      <p className="mb-2 text-sm text-slate-400">
        New password for <span className="text-slate-200">{user.username}</span>. They will be signed out
        everywhere{isSelf && ', including this browser'}.
      </p>
      <div className="flex flex-wrap gap-2">
        <input
          type={show ? 'text' : 'password'} required minLength={12} maxLength={128} autoComplete="new-password"
          aria-label="New password" value={password} onChange={(e) => setPassword(e.target.value)}
          className={`${input} max-w-xs`}
        />
        <button type="button" onClick={() => setShow((s) => !s)} className={buttonSecondary}>
          {show ? 'Hide' : 'Show'}
        </button>
        <button type="button" onClick={() => { setPassword(generatePassword()); setShow(true) }} className={buttonSecondary}>
          Generate
        </button>
        <button type="submit" disabled={update.isPending} className={buttonPrimary}>
          Save
        </button>
        <button type="button" onClick={onDone} className={buttonSecondary}>
          Cancel
        </button>
      </div>
    </form>
  )
}
