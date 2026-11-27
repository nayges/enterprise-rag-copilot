import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, getDemoUser, setDemoUser } from './api'
import type { Config, User } from './types'

interface Ctx { config: Config | null; users: User[]; user: User | null; switchUser: (email: string) => void; error: string | null }
const AppCtx = createContext<Ctx>({ config: null, users: [], user: null, switchUser: () => {}, error: null })

export function AppProvider({ children }: { children: ReactNode }) {
  const [config, setConfig] = useState<Config | null>(null)
  const [users, setUsers] = useState<User[]>([])
  const [email, setEmail] = useState(getDemoUser())
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([api.config(), api.demoUsers()])
      .then(([c, u]) => { setConfig(c); setUsers(u) })
      .catch((e: Error) => setError(e.message))
  }, [])

  const switchUser = useCallback((e: string) => { setDemoUser(e); setEmail(e) }, [])
  const user = users.find((u) => u.email === email) ?? null
  return <AppCtx.Provider value={{ config, users, user, switchUser, error }}>{children}</AppCtx.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export const useApp = () => useContext(AppCtx)
