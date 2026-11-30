# AXIOM implementation and verification

AXIOM runs as a private, single-user document workspace and supports all ten chunking strategies. Its verified paths include local document processing, retrieval benchmarks, Ollama generation with page citations, and browser navigation from retrieved passages to the underlying document.

## Repository audit

The original five-file CLI loads PDF pages with PyPDFLoader, cleans whitespace and line breaks, runs embedding-based semantic chunking with a 90th-percentile threshold, builds a FAISS index, retrieves four passages, and passes them to Gemini with up to ten recent history messages. Its cached index relied on PDF modification time, loaded a pickle metadata file, and retried rate-limit errors indefinitely. It lacked file ingestion controls, validated citations, page links, strategy comparison, and a shared source-span evaluation.

The existing workspace also contained an uncommitted FastAPI scaffold. The audit found missing router modules, an uninstalled async SQLAlchemy dependency, failed deletion due to an incorrect unlink argument, lossy chunk offset computation, placeholder semantic fallbacks, and index construction without a complete model manifest. The implementation builds on that scaffold.

The tracked baseline remains identifiable at `23e76f3`. Its requirements resolved in an isolated Python 3.12 environment. The CLI started through its missing-key check. Gemini answers and the historical cached index behavior required credentials or artifacts unavailable for that run. The current legacy CLI rebuilds its FAISS index in memory and bounds retries. No license file was present in the checkout. The original PDF remains in the checkout and is excluded from the container context and automatic ingestion.

## Architecture

| Layer | Implementation |
| --- | --- |
| UI | React 19, strict TypeScript, Vite 7, Redux Toolkit, RTK Query, React Router, Radix Dialog, Lucide, Sonner, React Markdown and Highlight.js |
| Visualization | React Three Fiber and Three.js, React Flow, native SVG and CSS charts, accessible vector table |
| API | Python 3.12, FastAPI, Pydantic Settings, Uvicorn, SQLAlchemy async |
| Ingestion | PyMuPDF, optional Tesseract, python-docx, UTF-8 text and Markdown, SHA-256 identities and Unicode offsets |
| Retrieval | Qdrant local or server, cosine vectors, BM25, weighted reciprocal rank fusion, optional MMR, cross-encoder and neighboring context |
| Providers | Local Sentence Transformers and Gemini embeddings, Ollama and Gemini generation, optional exact FAISS baseline |
| Evaluation | Source-span scoring, deterministic answer checks, PCA from scikit-learn, cl100k_base reference tokens |
| Verification | Pytest, Ruff, Vitest, Playwright and axe-core |

SQLite stores document and job records, index manifests, settings, conversations, and benchmark runs. Originals stay in bounded private upload storage. Qdrant uses one collection for each document version, strategy configuration, and embedding identity. Indexed payloads carry evidence text, page and section metadata, offsets, and parent links. Local embedding cache keys include the provider, model revision, task, and text hash. Long MiniLM inputs are embedded in model-token windows and pooled. The API rejects incompatible index combinations.

Document and index jobs run under bounded concurrency and check for cancellation at processing boundaries. SQLite records persist across restarts. Interrupted jobs are marked for retry. Indexes become searchable after vector insertion succeeds. Reprocessing marks prior indexes stale if the extracted text changes. Document deletion removes the original, associated Qdrant collections, metadata, affected assistant turns, and related benchmark runs. An interrupted deletion leaves a retryable state.

Chat retrieves against its selected index scope, validates citation IDs and verbatim quotes, and can abstain when evidence is missing or a generated answer fails validation. The stream reports stages and evidence while generation runs. Answer text is buffered until validation, then delivered as SSE frames. Query trace timings reflect the recorded source ingestion, primary index build, and live query stages. The API separately labels those sources of timing.

```text
backend/app/api/v1/      API routes and request models
backend/app/core/        Configuration and SQLAlchemy initialization
backend/app/models/      Persistence models
backend/app/rag/         Loading, chunking, embeddings, retrieval and generation
backend/app/workers/     Bounded job execution and recovery
backend/tests/          Unit and integration tests
frontend/src/components/ Shared UI and visualizations
frontend/src/pages/     Landing and nine workspace routes
frontend/src/store/     Redux, typed API contracts and SSE parsing
frontend/tests/         Browser regression and capture scripts
evaluation/            Reviewable benchmark questions and source anchors
scripts/               Setup, development, verification and benchmark commands
docs/                  Implementation, API and deployment references
```

[API reference](api.md) · [Deployment instructions](deployment.md) · [Backend configuration](../backend/.env.example)

## Chunking strategies

| Strategy | Behavior |
| --- | --- |
| Fixed-size character | Deterministic character windows with configurable overlap |
| Sliding window | Overlapping token windows with an independent window size |
| Recursive character | Prioritized section, paragraph, line, sentence, and word separators with character fallback |
| Token-based | Strict cl100k_base reference-token limits and Unicode-safe source boundaries |
| Sentence-based | Sentence grouping, abbreviation and list handling, overlap, and an oversized-sentence token fallback |
| Semantic | Batched boundary embeddings with percentile, standard deviation, IQR, and gradient breakpoints |
| Section-aware | Heading and numbered-clause boundaries, hierarchical metadata, and separator-aware splitting of long sections |
| Hierarchical | Token-budgeted parent context and smaller searchable children |
| Proposition-based | Provider-selected exact source support with strict extractive validation and labeled deterministic fallback |
| Adaptive hybrid | Document structure, embedding-based topic changes, token and sentence limits, parent links, and recorded boundary reasons |

## Measured rulebook benchmark

The benchmark used the local eight-page rulebook, default strategy parameters, the same pinned MiniLM revision and embedding pipeline, Qdrant Local, hybrid retrieval, and K=5. Shared query embeddings were warmed before timing. The dataset contains 46 questions and 43 annotated retrieval cases. Three questions without evidence anchors contribute to latency only. Each result is a mean across scored questions. The annotations are reviewable and still require independent human review.

A relevant hit covers at least half of a ground-truth span. Precision counts ranks that introduce a new span and divides by K. nDCG discounts newly covered spans by rank and normalizes by the total relevant spans. Evidence coverage measures the fraction of annotated characters covered by the union of retrieved source ranges. The proposition row used the labeled sentence fallback for this run.

| Strategy | Chunks | Recall@5 | Precision@5 | MRR | nDCG@5 | Coverage | P50 ms | P95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed Size | 25 | 94.2% | 19.1% | 0.844 | 0.866 | 94.2% | 5.76 | 6.82 |
| Sliding Window | 6 | 98.8% | 20.0% | 0.899 | 0.918 | 98.8% | 4.48 | 6.49 |
| Recursive Character | 26 | 95.3% | 19.1% | 0.716 | 0.776 | 95.3% | 5.73 | 6.05 |
| Token Based | 10 | 96.5% | 19.5% | 0.850 | 0.875 | 96.5% | 4.93 | 5.48 |
| Sentence Based | 35 | 94.2% | 19.1% | 0.802 | 0.835 | 94.2% | 6.14 | 9.69 |
| Semantic | 17 | 96.5% | 19.5% | 0.842 | 0.871 | 96.5% | 4.93 | 6.00 |
| Section Aware | 19 | 94.2% | 19.1% | 0.776 | 0.809 | 94.2% | 2.01 | 4.85 |
| Hierarchical | 17 | 96.5% | 19.5% | 0.861 | 0.883 | 96.5% | 2.46 | 2.53 |
| Proposition Based | 168 | 84.9% | 17.7% | 0.748 | 0.763 | 85.4% | 13.01 | 16.16 |
| Adaptive Hybrid | 19 | 94.2% | 19.1% | 0.795 | 0.824 | 94.2% | 5.11 | 14.49 |

There were zero failed index builds and zero failed retrieval cases. Sliding window had the highest recall on this benchmark. Its six searchable chunks make the recall result sensitive to K and chunk length. These measurements describe one document and one retrieval configuration. The [local JSON export](../output/benchmark/rulebook-results.json) includes Hit Rate, per-question records, storage size, and index and embedding timings.

The Ollama rulebook smoke test returned a page 8 citation for a supported eligibility question. The exact-source proposition preview made one generator call. An opt-in answer evaluation returned citation correctness and coverage of 1.0 for one annotated case. The literal answer-match check missed the longer correct paraphrase. Independent ratings of answer correctness, faithfulness, and relevance remain outside this measured benchmark.

## Verification

| Check | Result |
| --- | --- |
| Backend | 41 pytest checks passed including real MiniLM, Qdrant, hybrid retrieval, cross-encoder reranking, PCA, FAISS, OCR, cancellation, deletion retry, and evaluation |
| Frontend | Strict TypeScript and Vite production build passed. Two Vitest protocol checks passed. |
| Chrome | Three Playwright checks passed. Tested all routes, desktop, tablet and mobile layouts, the keyboard command palette, drag-and-drop upload, two separate indexes, streamed evidence, deletion and PDF page navigation. |
| Accessibility | The tested overview passed automated axe WCAG 2.0, 2.1 and 2.2 A/AA rule checks. Keyboard navigation and responsive layout were also checked. Full manual accessibility conformance remains unverified. |
| Local generation | Real Ollama generated cited answers. The synthetic run additionally verified page 2 navigation, insufficient-evidence behavior, and deletion. |
| Frontend dependencies | The npm production dependency advisory check returned zero reported findings. |
| Python lint | Ruff passed for the backend and verification scripts. |

The backend suite uses controlled vectors only for boundary and cache unit tests. Integration and rulebook retrieval used the real local models. The production build reports a large lazy-loaded Three.js chunk. Backend tests emit deprecation warnings from native bindings and the HTTP test client.

### Local screenshots

- [Landing, desktop](../output/playwright/landing-webgl.png) · [Landing, mobile](../output/playwright/landing-mobile.png)
- [Overview](../output/playwright/overview-desktop.png) · [Chunking Lab, tablet](../output/playwright/chunking-tablet.png)
- [Evidence viewer](../output/playwright/assistant-evidence.png) · [Original PDF page viewer](../output/playwright/pdf-page-two.png)
- [Recorded pipeline trace](../output/playwright/pipeline-trace.png) · [Ivory theme on mobile](../output/playwright/settings-mobile-ivory.png)
- [Real 3D embedding projection](../output/playwright/vector-real-3d.png) · [Measured evaluation leaderboard](../output/playwright/evaluation-results.png) · [Chunk comparison](../output/playwright/chunking-comparison.png)

## Local security and release limits

The single-user boundary uses loopback serving, an allowed-host list, restricted origins, local request and upload budgets, extension and signature validation, safe filenames, archive expansion limits, private storage, and source-aware deletion. Retrieved passages enter the generator as untrusted data. The frontend renders Markdown with raw HTML and remote images disabled. Citation validation checks references and quotes. A valid citation ID alone cannot establish that the attached passage entails a generated claim.

Individual provider pricing and model-specific token costs are absent from the measured benchmark. Gemini is wired with documented model IDs. The live Gemini smoke test needs credentials. Separate Qdrant server, PostgreSQL, the Docker image and Vercel and Render deployments were unverified locally. Public operation requires account authentication and ownership enforcement, durable workers, migration and rollback procedures, and production storage and monitoring. The browser viewport pass ran on the available Apple M2 host. Low-power hardware performance and full accessibility conformance remain open.

## Partial and unverified scope

- Query rewriting and multi-query expansion use bounded text heuristics. PCA is the available projection. UMAP and t-SNE are optional extensions.
- The browser PDF viewer renders page images with PyMuPDF and includes selectable extracted text. Detection recorded 11 tables in the supplied PDF. Complex table reading order and unusual OCR layouts need manual review.
- Provider and model changes use environment configuration. The Settings page persists retrieval defaults. Upload jobs and their progress survive as metadata. The worker executes in one process and retries interrupted jobs through the API.
- Answer evaluation supports citation spans, literal matching and abstention. Production-grade claim entailment, human rating workflows, and provider cost accounting remain open.
