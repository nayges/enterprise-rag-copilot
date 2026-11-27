export interface Role { id: number; name: string; description: string; is_admin: boolean }
export interface User { id: number; email: string; display_name: string; role: Role }
export interface Config {
  app_name: string; mode: 'demo' | 'production'; answer_engine: string; embeddings: string; embeddings_label: string
  vector_store: string; vector_store_status: string; top_k: number; min_query_coverage: number
}
export interface Citation {
  id: number; rank: number; chunk_id: number; document_id: number; document_title: string; document_version: number
  section: string; quote: string; verified: boolean; score: number
}
export interface CitationDetail extends Citation {
  chunk_text: string; quote_start: number; quote_end: number; family_key: string; is_current: boolean; effective_date: string | null
}
export interface Message {
  id: number; sender: 'user' | 'assistant'; content: string; abstained: boolean; abstain_reason: string | null
  engine: string | null; retrieval_mode: string | null; latency_ms: number | null; created_at: string
  citations: Citation[]; feedback: number | null
}
export interface VersionNote { family_key: string; current_version: number; effective_date: string | null; superseded_versions: number[] }
export interface ChatResponse { conversation_id: number; message: Message; version_notes: VersionNote[]; notes: string[]; query_flagged: boolean }
export interface ConversationSummary { id: number; title: string; created_at: string; message_count: number }
export interface ConversationDetail { id: number; title: string; created_at: string; messages: Message[] }
export interface DocumentInfo {
  id: number; family_key: string; title: string; version: number; is_current: boolean; effective_date: string | null
  classification: string; source_filename: string; mime_type: string; char_count: number; injection_flags: number
  superseded_by_id: number | null; created_at: string; roles: string[]; chunk_count: number
}
export interface ChunkInfo { id: number; ordinal: number; section: string; text: string; char_start: number; char_end: number; injection_flagged: boolean }
export interface Usage {
  totals: Record<string, number | null>
  per_day: { day: string; questions: number; abstained: number }[]
  per_role: { role: string; questions: number; abstained: number }[]
  top_documents: { title: string; citations: number }[]
  abstain_reasons: { reason: string; count: number }[]
  feedback_reasons: { reason: string; count: number }[]
  provenance: string
}
export interface EvalRow {
  id: string; category: string; user: string; answerable: boolean; abstained: boolean; abstain_reason: string | null
  correct_decision: boolean; recall_hit: boolean | null; citation_correct: boolean | null; fact_hit: boolean | null
  leak: boolean; latency_ms: number; coverage: number
}
export interface EvalRun { id?: number; created_at?: string; metrics: Record<string, unknown>; results: EvalRow[] }
