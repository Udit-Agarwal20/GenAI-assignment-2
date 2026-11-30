export type DocumentRecord = {
  id: string; filename: string; status: string; file_size: number; page_count: number | null;
  collection: string; created_at: string; error_message: string | null; document_version: string;
  mime_type: string; extracted_text_preview?: string; chunk_count?: number; embedding_models?: string[];
}
export type ParamValue = string | number | boolean | string[]
export type Params = Record<string, ParamValue>
export type Parameter = { name: string; label: string; default: ParamValue; min?: number; max?: number;
  step?: number; options?: string[]; type: 'int' | 'float' | 'bool' | 'select' | 'text' | 'list' }
export type Strategy = {id: string; name: string; description: string; requires_embedding: boolean;
  requires_llm: boolean; params: Parameter[]}
export type IndexRecord = {id: string; name: string; status: string; document_id: string; strategy_id: string;
  embedding_model: string; configuration_hash: string; strategy_config: Params; chunk_count: number;
  index_size_bytes: number | null; error_message: string | null; manifest: Record<string, unknown>}
export type Chunk = {
  chunk_id: string; original_text: string; normalized_text: string; source_start_offset: number; source_end_offset: number;
  token_count: number; char_count: number; page_start: number | null; page_end: number | null;
  section_title: string | null; section_path: string | null; document_id: string; filename?: string;
  document_version: string; parent_chunk_id: string | null; strategy_id: string; strategy_version: string;
  configuration_hash: string; index_id?: string; metadata: { boundary_reason?: string; is_parent?: boolean; fallback?: boolean; proposition?: string };
}
export type Metrics = {total_chunks: number; searchable_chunks: number; avg_token_count: number; median_token_count: number;
  min_token_count: number; max_token_count: number; token_distribution: number[]; source_coverage: number;
  overlap_ratio: number; duplicate_ratio: number; processing_time_ms: number; provider_calls: number; tokenizer: string}
export type Preview = {strategy_id: string; source_text: string; chunks: Chunk[]; metrics: Metrics}
export type Job = {id: string; status: string; type: string; document_id: string; error_message?: string;
  progress?: {current?: number; total?: number; message?: string; index_id?: string}}
export type Citation = {id: string; document_id: string; chunk_id: string; filename?: string; page: number | null;
  section?: string; text_snippet: string; source_start_offset: number; source_end_offset: number}
export type Stage = {name: string; duration_ms?: number; status?: string; [key: string]: unknown}
export type Trace = {query: string; stages: Stage[]; total_duration_ms?: number; id?: string; conversation_id?: string}
export type Message = {id: string; role: 'user' | 'assistant'; content: string; citations: Citation[];
  retrieval_data?: {chunks: Chunk[]}; pipeline_trace?: Trace; created_at?: string}
export type Conversation = {id: string; title: string; updated_at: string; index_id: string | null; messages?: Message[]}
export type Evaluation = {id: string; name: string; status: string; results?: {leaderboard: Leaderboard[];
  top_k: number; mode: string}}
export type Leaderboard = {index_id: string; name: string; strategy_id: string; metrics: Record<string, number>;
  failed: number; scored_examples: number; p50_ms: number | null; p95_ms: number | null;
  index_size_bytes: number | null; cases: unknown[]}
export type Example = {question: string; expected_answer?: string; category?: string; history?: string[];
  evidence: {start: number; end: number; page?: number}[]}
export type Analytics = {document_count: number; indexed_documents: number; ready_indexes: number; total_chunks: number;
  strategies: number; query_count: number; median_retrieval_ms: number | null; storage_bytes: number;
  jobs: Job[]; conversations: Conversation[]; evaluations: Evaluation[]; traces: Trace[]}
export type Settings = {mode: string; llm_provider: string; generation_enabled: boolean; generation_model: string | null;
  embedding_provider: string; embedding_model: string; reranker_model: string; max_upload_size_mb: number;
  max_context_tokens: number; default_retrieval_k: number; qdrant_mode: string; ocr_enabled: boolean;
  external_document_processing: boolean}
export type Point = Pick<Chunk, 'chunk_id'|'document_id'|'filename'|'page_start'|'section_title'|'strategy_id'|'original_text'> &
  {index_id: string; coordinates: [number, number, number]}
export type Projection = {points: Point[]; method: string; query: [number, number, number] | null;
  explained_variance: number[]; sample_limit: number}
export type SearchHit = {chunk: Chunk; first_stage_rank: number; dense_rank?: number; lexical_rank?: number; reranked_position?: number}
