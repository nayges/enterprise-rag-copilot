import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { useApp } from '../state'
import type { CitationDetail, ConversationSummary, Message, VersionNote } from '../types'
import { Empty, ErrorBox, Spinner } from '../ui'

const SUGGESTIONS: Record<string, string[]> = {
  employee: ['How many vacation days do full-time employees get per year?', 'What is the daily meal allowance during business travel?',
    'What is the salary band for a Senior Data Engineer?', 'What is the dress code for the Paris office?'],
  hr: ['What is the salary band for a Senior Data Engineer?', 'How long is paid parental leave for primary caregivers?'],
  finance: ['Within how many working days must the quarterly close be completed?', 'Above what amount do expenses need finance approval?'],
  engineering: ['How quickly must a SEV1 page be acknowledged?', 'What is the minimum password length?'],
  admin: ['What is the salary band for an Engineering Manager?', 'Who approves vendor contracts above $25,000?'],
}

const REASONS: Record<string, string> = {
  no_accessible_evidence: 'No document you can access matched this question.',
  no_matching_evidence: 'Retrieved passages did not contain matching evidence.',
  insufficient_evidence_coverage: 'The evidence found does not cover the question well enough.',
  question_has_no_searchable_terms: 'The question has no searchable terms.',
  citation_verification_failed: 'The model\u2019s citations could not be verified.',
  model_abstained: 'The model reported that the evidence is insufficient.',
  answer_failed_safety_check: 'The generated answer failed a safety check.',
}

interface Turn { message: Message; notes?: VersionNote[]; extra?: string[] }

export default function AskPage() {
  const { user } = useApp()
  const [convs, setConvs] = useState<ConversationSummary[]>([])
  const [convId, setConvId] = useState<number | null>(null)
  const [turns, setTurns] = useState<Turn[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [citation, setCitation] = useState<CitationDetail | null>(null)
  const [citationLoading, setCitationLoading] = useState(false)
  const endRef = useRef<HTMLDivElement>(null)

  const loadConvs = useCallback(() => { api.conversations().then(setConvs).catch(() => {}) }, [])
  useEffect(loadConvs, [loadConvs])
  useEffect(() => { endRef.current?.scrollIntoView?.({ behavior: 'smooth' }) }, [turns])

  const openConv = async (id: number) => {
    setError(null); setCitation(null)
    try {
      const c = await api.conversation(id)
      setConvId(id)
      setTurns(c.messages.map((m) => ({ message: m })))
    } catch (e) { setError((e as Error).message) }
  }

  const send = async (text: string) => {
    const q = text.trim()
    if (q.length < 2 || busy) return
    setBusy(true); setError(null); setInput('')
    const pending: Message = { id: -Date.now(), sender: 'user', content: q, abstained: false, abstain_reason: null, engine: null,
      retrieval_mode: null, latency_ms: null, created_at: new Date().toISOString(), citations: [], feedback: null }
    setTurns((t) => [...t, { message: pending }])
    try {
      const r = await api.chat(q, convId)
      setConvId(r.conversation_id)
      setTurns((t) => [...t, { message: r.message, notes: r.version_notes, extra: [...r.notes, ...(r.query_flagged ? ['Your question contained instruction-like text; it was treated as a plain question.'] : [])] }])
      loadConvs()
    } catch (e) {
      setError((e as Error).message)
      setTurns((t) => t.filter((x) => x.message.id !== pending.id))
      setInput(q)
    } finally { setBusy(false) }
  }

  const showCitation = async (id: number) => {
    setCitationLoading(true)
    try { setCitation(await api.citation(id)) } catch (e) { setError((e as Error).message) } finally { setCitationLoading(false) }
  }

  const rate = async (m: Message, rating: 1 | -1) => {
    try {
      await api.feedback(m.id, rating, rating === 1 ? 'helpful' : (m.abstained ? 'other' : 'wrong'))
      setTurns((t) => t.map((x) => (x.message.id === m.id ? { ...x, message: { ...x.message, feedback: rating } } : x)))
    } catch (e) { setError((e as Error).message) }
  }

  const newChat = () => { setConvId(null); setTurns([]); setCitation(null); setError(null) }

  return (
    <div className="grid gap-4 lg:grid-cols-[220px_minmax(0,1fr)_340px]">
      <aside className="card h-fit p-3" aria-label="Conversations">
        <button className="btn-primary mb-3 w-full" onClick={newChat}>New conversation</button>
        {convs.length === 0 ? <p className="text-xs text-slate-500">No conversations yet.</p> : (
          <ul className="space-y-1">
            {convs.map((c) => (
              <li key={c.id}>
                <button onClick={() => openConv(c.id)}
                  className={`w-full truncate rounded px-2 py-1 text-left text-sm ${c.id === convId ? 'bg-teal-50 text-teal-800' : 'text-slate-700 hover:bg-slate-100'}`}>
                  {c.title}
                </button>
              </li>
            ))}
          </ul>
        )}
      </aside>

      <section className="card flex min-h-[60vh] flex-col" aria-label="Chat">
        <div className="mb-3 text-xs text-slate-500">
          Asking as <strong>{user?.display_name}</strong> — you only get answers from documents the <code>{user?.role.name}</code> role may read.
        </div>
        <div className="flex-1 space-y-4 overflow-y-auto" data-testid="chat-log">
          {turns.length === 0 && (
            <div>
              <Empty>Ask a question about company policies. Answers cite their sources; if the documents you can access don&apos;t cover it, the copilot says so.</Empty>
              <div className="mt-4 flex flex-wrap gap-2">
                {(SUGGESTIONS[user?.role.name ?? 'employee'] ?? SUGGESTIONS.employee).map((s) => (
                  <button key={s} className="btn-secondary text-left" onClick={() => send(s)}>{s}</button>
                ))}
              </div>
            </div>
          )}
          {turns.map(({ message: m, notes, extra }) => m.sender === 'user' ? (
            <div key={m.id} className="ml-auto max-w-[85%] rounded-xl bg-teal-700 px-4 py-2 text-sm text-white">{m.content}</div>
          ) : (
            <div key={m.id} data-testid="answer" data-abstained={m.abstained}
              className={`max-w-[95%] rounded-xl border px-4 py-3 text-sm ${m.abstained ? 'border-amber-200 bg-amber-50' : 'border-slate-200 bg-white'}`}>
              {m.abstained && <div className="mb-1 text-xs font-semibold uppercase text-amber-800">Not enough evidence — abstained</div>}
              <p className="whitespace-pre-wrap text-slate-800">{m.content}</p>
              {m.abstained && m.abstain_reason && <p className="mt-1 text-xs text-amber-800">{REASONS[m.abstain_reason] ?? m.abstain_reason}</p>}
              {m.citations.length > 0 && (
                <div className="mt-3 space-y-1" aria-label="Sources">
                  {m.citations.map((c) => (
                    <button key={c.id} data-testid="citation" onClick={() => showCitation(c.id)}
                      className="flex w-full items-start gap-2 rounded-md border border-slate-200 px-2 py-1 text-left text-xs hover:bg-slate-50">
                      <span className="badge bg-teal-100 text-teal-800">[{c.rank}]</span>
                      <span className="min-w-0 flex-1"><strong>{c.document_title}</strong> v{c.document_version}{c.section && ` · ${c.section}`}</span>
                      <span className={`badge ${c.verified ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'}`}>{c.verified ? 'verified quote' : 'unverified'}</span>
                    </button>
                  ))}
                </div>
              )}
              {notes && notes.length > 0 && notes.map((n) => (
                <p key={n.family_key} data-testid="version-note" className="mt-2 text-xs text-slate-600">
                  ℹ️ Answered from the current version v{n.current_version}{n.effective_date && ` (effective ${n.effective_date})`}; superseded version(s) {n.superseded_versions.map((v) => `v${v}`).join(', ')} were excluded.
                </p>
              ))}
              {extra?.map((x) => <p key={x} className="mt-1 text-xs text-slate-500">{x}</p>)}
              <div className="mt-2 flex items-center gap-3 text-xs text-slate-500">
                <span>{m.engine} · {m.retrieval_mode} · {m.latency_ms?.toFixed(0)} ms</span>
                <span className="ml-auto">Helpful?</span>
                <button aria-label="Helpful" aria-pressed={m.feedback === 1} data-testid="thumbs-up" onClick={() => rate(m, 1)}
                  className={`rounded px-1.5 ${m.feedback === 1 ? 'bg-emerald-100' : 'hover:bg-slate-100'}`}>👍</button>
                <button aria-label="Not helpful" aria-pressed={m.feedback === -1} data-testid="thumbs-down" onClick={() => rate(m, -1)}
                  className={`rounded px-1.5 ${m.feedback === -1 ? 'bg-rose-100' : 'hover:bg-slate-100'}`}>👎</button>
              </div>
            </div>
          ))}
          {busy && <Spinner label="Retrieving evidence and composing a grounded answer…" />}
          <div ref={endRef} />
        </div>
        {error && <div className="mt-3"><ErrorBox error={error} /></div>}
        <form className="mt-4 flex gap-2" onSubmit={(e) => { e.preventDefault(); send(input) }}>
          <label htmlFor="question" className="sr-only">Question</label>
          <input id="question" data-testid="question" className="input" placeholder="Ask about policies, benefits, procedures…"
            value={input} maxLength={1000} onChange={(e) => setInput(e.target.value)} disabled={busy} />
          <button className="btn-primary" type="submit" disabled={busy || input.trim().length < 2}>Ask</button>
        </form>
      </section>

      <aside className="card h-fit lg:sticky lg:top-4" aria-label="Citation viewer" data-testid="citation-panel">
        <h2 className="mb-2 text-sm font-semibold text-slate-900">Source viewer</h2>
        {citationLoading ? <Spinner /> : !citation ? (
          <p className="text-xs text-slate-500">Click a source under an answer to see the exact passage it came from.</p>
        ) : (
          <div className="text-sm">
            <div className="font-medium text-slate-900">{citation.document_title} <span className="text-slate-500">v{citation.document_version}</span></div>
            <div className="mb-2 text-xs text-slate-500">
              {citation.section || 'No section'} · {citation.effective_date ? `effective ${citation.effective_date}` : 'no date'} ·{' '}
              {citation.is_current ? 'current version' : 'superseded version'}
            </div>
            <p className="whitespace-pre-wrap rounded-md bg-slate-50 p-3 text-xs leading-relaxed text-slate-700" data-testid="citation-text">
              {citation.chunk_text.slice(0, citation.quote_start)}
              <mark>{citation.chunk_text.slice(citation.quote_start, citation.quote_end)}</mark>
              {citation.chunk_text.slice(citation.quote_end)}
            </p>
            <p className="mt-2 text-xs text-slate-500">{citation.verified ? 'The highlighted quote was found verbatim in this passage.' : 'Quote could not be verified.'}</p>
          </div>
        )}
      </aside>
    </div>
  )
}
