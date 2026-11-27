import { NavLink, Outlet } from 'react-router-dom'
import { useApp } from './state'
import { ErrorBox } from './ui'

const NAV = [
  { to: '/', label: 'Ask', admin: false },
  { to: '/documents', label: 'Documents', admin: false },
  { to: '/dashboard', label: 'Usage dashboard', admin: true },
  { to: '/evaluation', label: 'Evaluation', admin: true },
  { to: '/about', label: 'How it works', admin: false },
]

export default function Layout() {
  const { config, users, user, switchUser, error } = useApp()
  return (
    <div className="min-h-screen">
      {config?.mode === 'demo' && (
        <div data-testid="demo-banner" className="bg-amber-100 px-4 py-2 text-center text-xs text-amber-900">
          <strong>Demo mode</strong> · synthetic documents for a fictional company · answers by the {config.answer_engine} ·
          {' '}{config.embeddings_label} · no paid API key in use
        </div>
      )}
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-4 px-4 py-3">
          <div className="flex items-center gap-2">
            <img src="/favicon.svg" alt="" className="h-7 w-7" />
            <span className="font-semibold text-slate-900">Enterprise RAG Copilot</span>
          </div>
          <nav aria-label="Main" className="flex flex-wrap gap-1">
            {NAV.filter((n) => !n.admin || user?.role.is_admin).map((n) => (
              <NavLink key={n.to} to={n.to} end
                className={({ isActive }) => `rounded-md px-3 py-1.5 text-sm ${isActive ? 'bg-teal-50 font-medium text-teal-800' : 'text-slate-600 hover:bg-slate-100'}`}>
                {n.label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <label htmlFor="user-switch" className="text-xs text-slate-500">Signed in as (demo)</label>
            <select id="user-switch" data-testid="user-switch" className="input w-auto py-1.5" value={user?.email ?? ''}
              onChange={(e) => switchUser(e.target.value)}>
              {users.map((u) => <option key={u.email} value={u.email}>{u.display_name}</option>)}
            </select>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6">
        {error && <div className="mb-4"><ErrorBox error={error} onRetry={() => location.reload()} /></div>}
        {user ? <Outlet key={user.email} /> : !error && <p className="text-sm text-slate-500">Loading users…</p>}
      </main>
    </div>
  )
}
