import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { useApp } from '../state'
import type { ChunkInfo, DocumentInfo } from '../types'
import { Empty, ErrorBox, PageTitle, Spinner } from '../ui'

const ROLES = ['employee', 'hr', 'finance', 'engineering', 'admin']
const CLASS_COLORS: Record<string, string> = {
  public: 'bg-emerald-100 text-emerald-800', internal: 'bg-slate-100 text-slate-700',
  confidential: 'bg-amber-100 text-amber-900', restricted: 'bg-rose-100 text-rose-800',
}

export default function DocumentsPage() {
  const { user } = useApp()
  const isAdmin = !!user?.role.is_admin
  const [docs, setDocs] = useState<DocumentInfo[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [showOld, setShowOld] = useState(false)
  const [selected, setSelected] = useState<DocumentInfo | null>(null)

  const load = useCallback(() => {
    setError(null)
    api.documents(showOld).then(setDocs).catch((e: Error) => setError(e.message))
  }, [showOld])
  useEffect(load, [load])

  return (
    <div>
      <PageTitle title="Documents" subtitle={isAdmin ? 'As knowledge-base admin you manage every document; chat answers still follow the ACLs.' : `Documents the ${user?.role.name} role can read.`} />
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_380px]">
        <section className="card overflow-x-auto">
          <label className="mb-3 flex items-center gap-2 text-sm text-slate-600">
            <input type="checkbox" checked={showOld} onChange={(e) => setShowOld(e.target.checked)} /> Show superseded versions
          </label>
          {error ? <ErrorBox error={error} onRetry={load} /> : docs === null ? <Spinner /> : docs.length === 0 ? <Empty>No documents are visible to your role.</Empty> : (
            <table className="w-full text-left text-sm" data-testid="documents-table">
              <thead className="text-xs uppercase text-slate-500">
                <tr><th className="py-2">Title</th><th>Version</th><th>Class</th><th>Readable by</th><th>Chunks</th><th>Flags</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {docs.map((d) => (
                  <tr key={d.id} className={`cursor-pointer hover:bg-slate-50 ${selected?.id === d.id ? 'bg-teal-50' : ''}`} onClick={() => setSelected(d)}>
                    <td className="py-2 pr-2 font-medium text-slate-800">{d.title}<div className="text-xs font-normal text-slate-500">{d.source_filename}</div></td>
                    <td>v{d.version} {!d.is_current && <span className="badge bg-slate-200 text-slate-700">superseded</span>}</td>
                    <td><span className={`badge ${CLASS_COLORS[d.classification]}`}>{d.classification}</span></td>
                    <td className="text-xs text-slate-600">{d.roles.join(', ')}</td>
                    <td>{d.chunk_count}</td>
                    <td>{d.injection_flags > 0 ? <span className="badge bg-rose-100 text-rose-800" title="Chunks containing instruction-like text">⚠ {d.injection_flags}</span> : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
        <div className="space-y-4">
          {selected && <DocDetail key={selected.id} doc={selected} isAdmin={isAdmin} onChanged={load} />}
          {isAdmin && <UploadForm onUploaded={load} docs={docs ?? []} />}
        </div>
      </div>
    </div>
  )
}

function DocDetail({ doc, isAdmin, onChanged }: { doc: DocumentInfo; isAdmin: boolean; onChanged: () => void }) {
  const [versions, setVersions] = useState<DocumentInfo[] | null>(null)
  const [chunks, setChunks] = useState<ChunkInfo[] | null>(null)
  const [roles, setRoles] = useState<string[]>(doc.roles)
  const [msg, setMsg] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    api.versions(doc.id).then(setVersions).catch((e: Error) => setError(e.message))
    api.chunks(doc.id).then(setChunks).catch((e: Error) => setError(e.message))
  }, [doc.id])
  const saveAcl = async () => {
    setError(null); setMsg(null)
    try { await api.updateAcl(doc.id, roles); setMsg('Access list updated.'); onChanged() } catch (e) { setError((e as Error).message) }
  }
  return (
    <section className="card" data-testid="doc-detail">
      <h2 className="font-semibold text-slate-900">{doc.title} <span className="text-slate-500">v{doc.version}</span></h2>
      <p className="text-xs text-slate-500">{doc.effective_date ? `Effective ${doc.effective_date}` : 'No effective date'} · {doc.char_count} characters</p>
      {error && <div className="mt-2"><ErrorBox error={error} /></div>}
      <h3 className="mt-3 text-xs font-semibold uppercase text-slate-500">Version history</h3>
      {versions === null ? <Spinner /> : (
        <ul className="mt-1 space-y-1 text-sm">
          {versions.map((v) => (
            <li key={v.id}>v{v.version} · {v.effective_date ?? 'n/a'} · {v.is_current ? <span className="badge bg-emerald-100 text-emerald-800">current</span> : <span className="badge bg-slate-200 text-slate-700">superseded</span>}</li>
          ))}
        </ul>
      )}
      {isAdmin && (
        <fieldset className="mt-3">
          <legend className="text-xs font-semibold uppercase text-slate-500">Access control (roles that can read)</legend>
          <div className="mt-1 flex flex-wrap gap-3 text-sm">
            {ROLES.map((r) => (
              <label key={r} className="flex items-center gap-1">
                <input type="checkbox" checked={roles.includes(r)} onChange={(e) => setRoles(e.target.checked ? [...roles, r] : roles.filter((x) => x !== r))} />{r}
              </label>
            ))}
          </div>
          <button className="btn-secondary mt-2" disabled={roles.length === 0} onClick={saveAcl}>Save access list</button>
          {msg && <span className="ml-2 text-xs text-emerald-700">{msg}</span>}
        </fieldset>
      )}
      <h3 className="mt-3 text-xs font-semibold uppercase text-slate-500">Chunks</h3>
      {chunks === null ? <Spinner /> : (
        <ol className="mt-1 max-h-72 space-y-2 overflow-y-auto text-xs">
          {chunks.map((c) => (
            <li key={c.id} className={`rounded border p-2 ${c.injection_flagged ? 'border-rose-200 bg-rose-50' : 'border-slate-200'}`}>
              <div className="mb-1 font-medium text-slate-600">#{c.ordinal} {c.section} {c.injection_flagged && <span className="text-rose-800">· flagged: instruction-like text (never used as answer text)</span>}</div>
              <p className="whitespace-pre-wrap text-slate-700">{c.text}</p>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}

function UploadForm({ onUploaded, docs }: { onUploaded: () => void; docs: DocumentInfo[] }) {
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [roles, setRoles] = useState<string[]>(['employee', 'hr', 'finance', 'engineering', 'admin'])
  const families = Array.from(new Set(docs.map((d) => d.family_key)))
  const submit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    form.set('roles', roles.join(','))
    if (!form.get('family_key')) form.delete('family_key')
    if (!form.get('effective_date')) form.delete('effective_date')
    setBusy(true); setError(null); setResult(null)
    try {
      const r = await api.upload(form)
      setResult(r.created ? `Stored ${r.document.title} v${r.document.version} (${r.document.chunk_count} chunks, index: ${r.index_status})${r.superseded_id ? ' — previous version superseded' : ''}.` : 'Identical content already exists; nothing changed.')
      onUploaded()
    } catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  return (
    <form className="card space-y-3" onSubmit={submit} aria-label="Upload document" data-testid="upload-form">
      <h2 className="font-semibold text-slate-900">Upload a document or new version</h2>
      <div><label className="label" htmlFor="file">File (.md, .txt, .html, .pdf · max 5 MB)</label>
        <input id="file" name="file" type="file" required accept=".md,.txt,.html,.htm,.pdf" className="text-sm" /></div>
      <div><label className="label" htmlFor="title">Title</label><input id="title" name="title" className="input" required minLength={3} maxLength={200} /></div>
      <div><label className="label" htmlFor="family_key">Document family (re-use one to publish a new version)</label>
        <input id="family_key" name="family_key" className="input" list="families" placeholder="auto from title" pattern="[a-z0-9][a-z0-9-]{1,79}" />
        <datalist id="families">{families.map((f) => <option key={f} value={f} />)}</datalist></div>
      <div className="grid grid-cols-2 gap-2">
        <div><label className="label" htmlFor="classification">Classification</label>
          <select id="classification" name="classification" className="input" defaultValue="internal">
            {['public', 'internal', 'confidential', 'restricted'].map((c) => <option key={c}>{c}</option>)}
          </select></div>
        <div><label className="label" htmlFor="effective_date">Effective date</label><input id="effective_date" name="effective_date" type="date" className="input" /></div>
      </div>
      <fieldset><legend className="label">Readable by</legend>
        <div className="flex flex-wrap gap-3 text-sm">
          {ROLES.map((r) => <label key={r} className="flex items-center gap-1"><input type="checkbox" checked={roles.includes(r)} onChange={(e) => setRoles(e.target.checked ? [...roles, r] : roles.filter((x) => x !== r))} />{r}</label>)}
        </div></fieldset>
      <button className="btn-primary" disabled={busy || roles.length === 0}>{busy ? 'Ingesting…' : 'Upload and index'}</button>
      {result && <p role="status" className="text-sm text-emerald-700">{result}</p>}
      {error && <ErrorBox error={error} />}
    </form>
  )
}
