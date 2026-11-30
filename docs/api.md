# AXIOM API

The default base URL is `http://127.0.0.1:8000/api/v1`. FastAPI publishes interactive documentation at `/api/docs` and the machine-readable contract at `/api/openapi.json`. The React client uses typed RTK Query contracts and a streaming client for chat.

| Resource | Endpoints and contracts |
| --- | --- |
| System | `GET /health`, `GET /ready`, `GET /analytics` |
| Documents | `GET /documents?collection=&q=&limit=&offset=`; `POST /documents` uses multipart `file` and optional `collection`; `GET /documents/{id}`; `POST /documents/{id}/process`; `DELETE /documents/{id}` |
| Sources | `GET /documents/{id}/pages/{page}` returns extracted text; `GET /documents/{id}/pages/{page}/image` renders the corresponding original PDF page; `GET /documents/{id}/file` returns the stored original |
| Jobs | `GET /jobs`, `GET /jobs/{id}`, `GET /jobs/{id}/events`, `POST /jobs/{id}/cancel` |
| Chunking | `GET /chunking/strategies`, `POST /chunking/preview`, `POST /chunking/compare`. Use `document_id` or `text`, a strategy ID, and its validated parameter object. |
| Indexes | `GET /indexes`, `POST /indexes`, `GET /indexes/{id}`, `DELETE /indexes/{id}`. Build with `document_id`, `strategy_id`, optional `params`, and an optional embedding override. |
| Retrieval | `POST /retrieval/search` accepts `query`, one to eight `index_ids`, retrieval mode, rank controls, and optional collection, section, page, version, and configuration filters. |
| Chat | `POST /chat/stream` accepts `message`, selected index IDs, optional `conversation_id`, and retrieval options, including opt-in neighboring context. Pass `regenerate: true` with the last user question to regenerate its answer. |
| History | `GET /conversations?q=&limit=&offset=` for title and message search, `GET /conversations/{id}`, `PATCH /conversations/{id}`, `DELETE /conversations/{id}` |
| Embeddings | `GET /vectors/projection?index_id=…&q=…&section=…&limit=…` accepts up to four repeated compatible index IDs and returns PCA coordinates and explained variance. |
| Evaluation | `GET /evaluations`, `POST /evaluations`, `GET /evaluations/{id}`. Submit a set of ready indexes, examples with source spans, a shared retrieval mode, and top K. |
| Settings | `GET /settings`, `PATCH /settings`. The patch accepts `max_context_tokens` and `default_retrieval_k`. Provider credentials stay in the process environment. |

Asynchronous mutations return HTTP 202 with a persisted job ID. Poll the job or consume its SSE events. Job states include `pending`, `running`, `completed`, `failed`, and `cancelled`. Cancellation is cooperative and observed at processing boundaries.

Chat sends `start`, `stage`, `evidence`, zero or more `chunk` frames, and `done`. The final frame includes resolved citations and a measured execution trace. Provider output is released only after validation. A provider failure sends an `error` event. A missing or unready index returns a normal HTTP error before streaming. Generation-disabled mode streams the retrieved evidence and an explicit status message.

Chunk offsets count Unicode code points in the extracted source. Ranges are start-inclusive and end-exclusive. Page numbers start at 1. PDF page images preserve the original page layout. Citation IDs are local to each answer. Retrieval and reranking scores are ranking signals.

| Status | Interpretation |
| --- | --- |
| 404 | Resource or source page does not exist |
| 409 | Duplicate, unready index, or conflicting resource state |
| 413 | Body or upload limit exceeded |
| 415 | Unsupported upload format |
| 422 | Validation failed |
| 429 | Local request budget exceeded |
| 503 | Storage or configured provider unavailable |
