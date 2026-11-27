import { useApp } from '../state'
import { PageTitle } from '../ui'

export default function AboutPage() {
  const { config } = useApp()
  return (
    <div className="max-w-3xl space-y-4">
      <PageTitle title="How it works" subtitle="What runs in this deployment, and what is simulated." />
      <section className="card text-sm" data-testid="runtime-config">
        <h2 className="mb-2 font-semibold">Runtime components</h2>
        <dl className="grid grid-cols-[180px_1fr] gap-y-1">
          <dt className="text-slate-500">Mode</dt><dd>{config?.mode}</dd>
          <dt className="text-slate-500">Answer engine</dt><dd>{config?.answer_engine}</dd>
          <dt className="text-slate-500">Embeddings</dt><dd>{config?.embeddings} — {config?.embeddings_label}</dd>
          <dt className="text-slate-500">Vector store</dt><dd>{config?.vector_store} ({config?.vector_store_status})</dd>
          <dt className="text-slate-500">Top-k / min coverage</dt><dd>{config?.top_k} / {config?.min_query_coverage}</dd>
        </dl>
      </section>
      <section className="card space-y-2 text-sm text-slate-700">
        <h2 className="font-semibold text-slate-900">Pipeline</h2>
        <ol className="list-decimal space-y-1 pl-5">
          <li><strong>Ingestion</strong> parses Markdown, text, HTML and PDF, chunks by section, flags instruction-like text, stores everything in PostgreSQL and indexes vectors in Qdrant.</li>
          <li><strong>ACL before retrieval</strong>: both the PostgreSQL full-text query and the Qdrant vector query filter by your role; results are re-checked in PostgreSQL.</li>
          <li><strong>Hybrid ranking</strong> fuses lexical and vector results with reciprocal rank fusion. Superseded versions are excluded.</li>
          <li><strong>Grounded answer</strong>: the extractive engine quotes evidence sentences verbatim; it abstains if they do not cover the question.</li>
          <li><strong>Citation verification</strong>: every quote must be found in the cited chunk; unverifiable answers become abstentions.</li>
        </ol>
        <p className="text-xs text-slate-500">All documents, people and numbers belong to a fictional company (Lakeshore Analytics Inc.).</p>
      </section>
    </div>
  )
}
