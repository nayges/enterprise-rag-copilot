import { useEffect, useState } from 'react'
import { api, ApiError } from '../api'
import { useApp } from '../state'
import type { EvalRun } from '../types'
import { Empty, ErrorBox, Kpi, PageTitle, Spinner } from '../ui'

const yes = (v: boolean | null) => (v === null ? '—' : v ? '✓' : '✗')

export default function EvaluationPage() {
  const { user } = useApp()
  const [run, setRun] = useState<EvalRun | null>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [exported, setExported] = useState<string | null>(null)
  useEffect(() => {
    api.latestEval().then(setRun).catch((e) => { if (!(e instanceof ApiError && e.status === 404)) setError(e.message) }).finally(() => setLoading(false))
  }, [])
  const start = async () => {
    setBusy(true); setError(null)
    try { setRun(await api.runEval()) } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  const exportReport = async (format: 'json' | 'csv') => {
    setError(null); setExported(null)
    try { setExported(await api.downloadEvalReport(format)) } catch (e) { setError((e as Error).message) }
  }
  if (!user?.role.is_admin) return <ErrorBox error="Evaluation is available to the admin role only." />
  const m = (run?.metrics ?? {}) as Record<string, number | string | null>
  return (
    <div>
      <PageTitle title="Evaluation" subtitle="Runs the 40-question synthetic test set (answerable, unanswerable, cross-role and injection probes) through the live retrieval and answer pipeline. Results are measured, not estimated." />
      <div className="flex flex-wrap items-center gap-2">
        <button className="btn-primary" onClick={start} disabled={busy} data-testid="run-eval">{busy ? 'Running…' : 'Run evaluation now'}</button>
        <button className="btn-secondary" onClick={() => exportReport('json')} disabled={!run || busy} data-testid="export-eval-json" title="Benchmark summary: headline metrics, latency breakdown, per-category results and failures">Export benchmark report (JSON)</button>
        <button className="btn-secondary" onClick={() => exportReport('csv')} disabled={!run || busy} data-testid="export-eval-csv" title="One row per evaluation question">Export questions (CSV)</button>
        {exported && <span className="text-xs text-slate-500" data-testid="export-status">Downloaded {exported}</span>}
      </div>
      {error && <div className="mt-3"><ErrorBox error={error} /></div>}
      {loading ? <div className="mt-4"><Spinner /></div> : !run ? <div className="mt-4"><Empty>No evaluation stored yet.</Empty></div> : (
        <>
          <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-4" data-testid="eval-metrics">
            <Kpi label={`Recall@${m.k}`} value={`${m.recall_at_k_pct}%`} hint={`${m.answerable} answerable questions`} />
            <Kpi label="Abstention accuracy" value={`${m.abstention_accuracy_pct}%`} hint={`${m.false_abstentions} false abstentions · ${m.false_answers} false answers`} />
            <Kpi label="Citation correctness" value={`${m.citation_correctness_pct}%`} hint="verified quote, expected & current document" />
            <Kpi label="Groundedness" value={`${m.groundedness_pct}%`} hint="answer sentences with a verified quote" />
            <Kpi label="Expected-fact hit rate" value={`${m.expected_fact_hit_pct}%`} />
            <Kpi label="Cross-role leaks" value={String(m.leaks)} hint="citations to forbidden documents" />
            <Kpi label="Latency p50 / p95" value={`${m.latency_p50_ms} / ${m.latency_p95_ms} ms`} />
            <Kpi label="Engine" value={String(m.engine)} hint={`${m.sample_size} questions${run.created_at ? ' · ' + new Date(run.created_at).toLocaleString() : ''}`} />
          </div>
          <section className="card mt-4 overflow-x-auto">
            <table className="w-full text-left text-xs" data-testid="eval-table">
              <thead className="uppercase text-slate-500"><tr><th className="py-1">ID</th><th>Category</th><th>User</th><th>Label</th><th>Outcome</th><th>Decision</th><th>Recall</th><th>Citations</th><th>Fact</th><th>Latency</th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {run.results.map((r) => (
                  <tr key={r.id} className={r.correct_decision ? '' : 'bg-rose-50'}>
                    <td className="py-1">{r.id}</td><td>{r.category}</td><td>{r.user.split('@')[0]}</td>
                    <td>{r.answerable ? 'answerable' : 'should abstain'}</td><td>{r.abstained ? `abstained (${r.abstain_reason})` : 'answered'}</td>
                    <td>{yes(r.correct_decision)}</td><td>{yes(r.recall_hit)}</td><td>{yes(r.citation_correct)}</td><td>{yes(r.fact_hit)}</td><td>{r.latency_ms} ms</td>
                  </tr>))}
              </tbody>
            </table>
          </section>
        </>
      )}
    </div>
  )
}
