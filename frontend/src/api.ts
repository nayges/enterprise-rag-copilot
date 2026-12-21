import type { ChatResponse, ChunkInfo, CitationDetail, Config, ConversationDetail, ConversationSummary, DocumentInfo, EvalRun, User, Usage } from './types'

const USER_KEY = 'rag.demoUser'
export const getDemoUser = () => localStorage.getItem(USER_KEY) ?? 'alex.employee@lakeshore.example'
export const setDemoUser = (email: string) => localStorage.setItem(USER_KEY, email)

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) { super(message); this.status = status }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  headers.set('X-Demo-User', getDemoUser())
  if (init.body && !(init.body instanceof FormData)) headers.set('Content-Type', 'application/json')
  let res: Response
  try {
    res = await fetch(path, { ...init, headers })
  } catch {
    throw new ApiError(0, 'Cannot reach the API server. Is the backend running?')
  }
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`
    try {
      const body = await res.json()
      if (typeof body.detail === 'string') detail = body.detail
      if (Array.isArray(body.errors)) detail += ': ' + body.errors.map((e: { msg: string }) => e.msg).join('; ')
    } catch { /* non-JSON error */ }
    throw new ApiError(res.status, detail)
  }
  return res.json() as Promise<T>
}

export const api = {
  config: () => request<Config>('/api/config'),
  demoUsers: () => request<User[]>('/api/demo-users'),
  me: () => request<User>('/api/me'),
  chat: (message: string, conversation_id?: number | null) =>
    request<ChatResponse>('/api/chat', { method: 'POST', body: JSON.stringify({ message, conversation_id: conversation_id ?? null }) }),
  conversations: () => request<ConversationSummary[]>('/api/conversations'),
  conversation: (id: number) => request<ConversationDetail>(`/api/conversations/${id}`),
  citation: (id: number) => request<CitationDetail>(`/api/citations/${id}`),
  feedback: (message_id: number, rating: 1 | -1, reason?: string) =>
    request<{ id: number; rating: number }>('/api/feedback', { method: 'POST', body: JSON.stringify({ message_id, rating, reason: reason ?? null }) }),
  documents: (includeSuperseded = false) => request<DocumentInfo[]>(`/api/documents?include_superseded=${includeSuperseded}`),
  versions: (id: number) => request<DocumentInfo[]>(`/api/documents/${id}/versions`),
  chunks: (id: number) => request<ChunkInfo[]>(`/api/documents/${id}/chunks`),
  upload: (form: FormData) => request<{ document: DocumentInfo; created: boolean; index_status: string; superseded_id: number | null }>('/api/documents', { method: 'POST', body: form }),
  updateAcl: (id: number, roles: string[]) => request<DocumentInfo>(`/api/documents/${id}/acl`, { method: 'PUT', body: JSON.stringify({ roles }) }),
  usage: () => request<Usage>('/api/admin/usage'),
  runEval: () => request<EvalRun>('/api/admin/evaluations', { method: 'POST' }),
  latestEval: () => request<EvalRun>('/api/admin/evaluations/latest'),
  /** Download the latest evaluation run as a JSON benchmark report or a per-question CSV (admin only). */
  downloadEvalReport: async (format: 'json' | 'csv') => {
    const res = await fetch(format === 'csv' ? '/api/admin/evaluations/report.csv' : '/api/admin/evaluations/report', {
      headers: { 'X-Demo-User': getDemoUser() },
    })
    if (!res.ok) throw new ApiError(res.status, res.status === 404 ? 'No evaluation has been run yet' : 'Could not export the evaluation report')
    const blob = await res.blob()
    const match = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') ?? '')
    const name = match?.[1] ?? (format === 'csv' ? 'evaluation-report.csv' : 'evaluation-report.json')
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = name
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
    return name
  },
}
