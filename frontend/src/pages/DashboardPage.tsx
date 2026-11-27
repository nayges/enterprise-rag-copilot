import { useCallback, useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api'
import { useApp } from '../state'
import type { Usage } from '../types'
import { Empty, ErrorBox, fmt, Kpi, PageTitle, Spinner } from '../ui'

const COLORS = ['#0f766e', '#f59e0b', '#6366f1', '#e11d48', '#64748b', '#84cc16']

export default function DashboardPage() {
  const { user } = useApp()
  const [u, setU] = useState<Usage | null>(null)
  const [error, setError] = useState<string | null>(null)
  const load = useCallback(() => { setError(null); api.usage().then(setU).catch((e: Error) => setError(e.message)) }, [])
  useEffect(load, [load])
  if (!user?.role.is_admin) return <ErrorBox error="The usage dashboard is available to the admin role only." />
  if (error) return <ErrorBox error={error} onRetry={load} />
  if (!u) return <Spinner />
  const t = u.totals
  return (
    <div>
      <PageTitle title="Usage dashboard" subtitle={u.provenance} />
      <div className="mb-4 flex justify-end"><button className="btn-secondary" onClick={load}>Refresh</button></div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4" data-testid="kpis">
        <Kpi testId="kpi-questions" label="Questions answered or abstained" value={fmt(t.questions)} />
        <Kpi label="Abstention rate" value={fmt(t.abstention_rate_pct, '%')} hint={`${fmt(t.abstained)} abstentions`} />
        <Kpi label="Avg / p95 latency" value={`${fmt(t.avg_latency_ms)} / ${fmt(t.p95_latency_ms)} ms`} hint="server-side, retrieval + answer" />
        <Kpi label="Feedback satisfaction" value={fmt(t.satisfaction_pct, '%')} hint={`👍 ${t.feedback_positive} · 👎 ${t.feedback_negative}`} />
        <Kpi label="Citations verified" value={fmt(t.citations_verified_pct, '%')} hint={`${fmt(t.citations)} citations stored`} />
        <Kpi label="Current documents" value={fmt(t.documents_current)} hint={`${fmt(t.document_versions)} versions · ${fmt(t.chunks)} chunks`} />
        <Kpi label="Flagged chunks" value={fmt(t.flagged_chunks)} hint="instruction-like text quarantined" />
        <Kpi label="Flagged questions" value={fmt(t.flagged_questions)} hint="injection-like user input" />
      </div>
      {t.questions === 0 ? <div className="mt-4"><Empty>No questions yet. Ask something on the Ask page and refresh.</Empty></div> : (
        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <section className="card"><h2 className="mb-2 text-sm font-semibold">Questions per day</h2>
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={u.per_day}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="day" fontSize={11} /><YAxis allowDecimals={false} fontSize={11} /><Tooltip /><Legend />
                <Bar dataKey="questions" fill="#0f766e" name="Questions" /><Bar dataKey="abstained" fill="#f59e0b" name="Abstained" /></BarChart>
            </ResponsiveContainer></section>
          <section className="card"><h2 className="mb-2 text-sm font-semibold">Questions by role</h2>
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={u.per_role}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="role" fontSize={11} /><YAxis allowDecimals={false} fontSize={11} /><Tooltip /><Legend />
                <Bar dataKey="questions" fill="#6366f1" name="Questions" /><Bar dataKey="abstained" fill="#f59e0b" name="Abstained" /></BarChart>
            </ResponsiveContainer></section>
          <section className="card"><h2 className="mb-2 text-sm font-semibold">Abstention reasons</h2>
            {u.abstain_reasons.length === 0 ? <Empty>No abstentions.</Empty> : (
              <ResponsiveContainer width="100%" height={240}>
                <PieChart><Pie data={u.abstain_reasons} dataKey="count" nameKey="reason" outerRadius={80} label>
                  {u.abstain_reasons.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}</Pie><Tooltip /><Legend /></PieChart>
              </ResponsiveContainer>)}
          </section>
          <section className="card"><h2 className="mb-2 text-sm font-semibold">Most cited documents</h2>
            {u.top_documents.length === 0 ? <Empty>No citations yet.</Empty> : (
              <ul className="space-y-1 text-sm">{u.top_documents.map((d) => (
                <li key={d.title} className="flex justify-between"><span>{d.title}</span><span className="font-medium">{d.citations}</span></li>))}</ul>)}
          </section>
        </div>
      )}
    </div>
  )
}
