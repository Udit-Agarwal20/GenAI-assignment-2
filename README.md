# AXIOM

**Every answer. Backed by evidence.**

AXIOM is a single-user document intelligence workspace. Upload sources, compare real chunk boundaries, build separate indexes, and inspect each cited answer and its retrieval trace. Local extraction, chunking, embeddings, indexing, and retrieval work without a paid API key.

## Start on macOS

Use Python 3.12 and Node 24. With Homebrew, `brew install uv` provides the Python environment manager. Setup downloads dependencies and the public tokenizer vocabulary. MiniLM weights download on the first index build if the local model cache is empty.

```bash
./scripts/setup.sh
./scripts/dev.sh
```

Open [AXIOM](http://127.0.0.1:5173/). Interactive [API documentation](http://127.0.0.1:8000/api/docs) and the [OpenAPI schema](http://127.0.0.1:8000/api/openapi.json) are available while the backend is running.

1. Open **AI Assistant**, pick a chunking method, and click **Upload PDF**. AXIOM extracts and indexes the PDF, then selects it for chat. To switch chunking methods on an existing PDF, select that document and choose **Use this method**.
2. Ask a question, then open a citation to verify the source page. Enable a generation provider for full answers.
3. Use **Knowledge Base** for TXT, Markdown, and DOCX uploads, or **Chunking Lab** to preview and tune strategy parameters. You can explicitly choose the checked-out `rulebook.pdf` for local work if you have permission.
4. Use **Vector Explorer** for the actual embedding projection, **Pipeline Inspector** for execution timings, and **Evaluation Studio** for source-span benchmarks.

## Generation and local models

Edit `backend/.env` and restart the API. The default `LLM_PROVIDER=disabled` gives a retrieval-only assistant. To enable local generation, install and start Ollama, pull a model that fits your machine, then set `LLM_PROVIDER=ollama` and `OLLAMA_MODEL`. The verified local smoke test used `gemma4:e2b`. Set `RERANKER_MODEL=cross-encoder/ms-marco-MiniLM-L-6-v2` to expose reranking.

For Gemini, set `GOOGLE_API_KEY` and select `LLM_PROVIDER=gemini`, `EMBEDDING_PROVIDER=gemini`, or both. The defaults are `gemini-3.5-flash-lite` and `gemini-embedding-001`. Verify availability for your API project before use. Gemini configurations can transmit source passages and queries to Google. Rebuild indexes to change embedding model, revision, or chunking configuration. [Gemini Developer API model and pricing reference](https://ai.google.dev/gemini-api/docs/pricing).

| Setting | Purpose |
| --- | --- |
| `LLM_PROVIDER`, `CHAT_MODEL`, `GOOGLE_API_KEY` | Generation and Gemini server credentials |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | Local generation endpoint and tag |
| `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL`, `EMBEDDING_REVISION`, `GEMINI_EMBEDDING_MODEL` | Dense and semantic-boundary embedding defaults |
| `EMBEDDING_CACHE_PATH`, `HF_HOME`, `TIKTOKEN_CACHE_DIR` | Persistent vector cache, model cache, and tokenizer vocabulary |
| `RERANKER_MODEL` | Optional local cross-encoder |
| `DATABASE_URL`, `UPLOAD_DIR` | Persistent metadata and originals |
| `QDRANT_PATH`, `QDRANT_URL`, `QDRANT_API_KEY` | Local embedded Qdrant or a configured server |
| `MAX_UPLOAD_SIZE_MB`, `MAX_DOCUMENT_CHARS`, `MAX_PDF_PAGES`, `WORKER_CONCURRENCY` | Ingestion and job limits |
| `ALLOWED_ORIGINS`, `MAX_CONTEXT_TOKENS`, `DEFAULT_RETRIEVAL_K`, `LOG_LEVEL` | HTTP access and retrieval defaults |
| `OCR_ENABLED` | Optional Tesseract fallback for scanned PDF pages |

For OCR on macOS, install Tesseract with `brew install tesseract` and set `OCR_ENABLED=true`. If needed, set `TESSDATA_PREFIX` to the installed language-data directory. See [backend/.env.example](backend/.env.example) for default values. The settings screen persists retrieval and context limits in the workspace database.

## Verify and benchmark

```bash
(cd backend && .venv/bin/python -m pytest)
npm --prefix frontend test
./scripts/build.sh
./scripts/verify-local.sh npm --prefix frontend run e2e
```

The browser suite uses installed Chrome and an isolated database. Model integration tests are opt-in for CI. To run them locally with cached MiniLM weights, set `AXIOM_REAL_MODEL_TESTS=1 HF_HUB_OFFLINE=1` before running pytest. Add the reranker setting to include cross-encoder verification. The verification script defaults to offline model loading. Set `HF_HUB_OFFLINE=0` to permit downloads.

To run all ten strategies against the supplied local rulebook after confirming permission, start the backend, then run:

```bash
backend/.venv/bin/python scripts/benchmark.py rulebook.pdf
```

The script writes source-span annotations and measured results under `output/benchmark/`. The annotations require human review. Run against a fresh workspace for an independent timing comparison. Set `--top-k` to change the retrieval cutoff. Install `backend/requirements-baseline.txt` if you also want the exact FAISS dense comparator in Evaluation Studio.

## Storage and deployment

SQLite holds workspace metadata and job state, Qdrant holds indexed vectors and source metadata, and uploads remain under `backend/data/uploads`. Back up these paths together. Data paths, secrets, local models, test captures, and generated benchmarks are ignored by Git.

The included Docker Compose stack binds the workspace to loopback. See [deployment notes](docs/deployment.md) for private Docker use and the Vercel and Render integration requirements. The current application assumes one trusted user.

See the [implementation and verification report](docs/implementation.md) for audit findings, architecture, benchmark methodology, measurements, and release limits. The original CLI is kept as a legacy FAISS/Gemini baseline. It rebuilds in memory from the local source and uses separate root dependencies. Use AXIOM's [migration notes](docs/deployment.md#migrate-from-the-cli) for reindexing.

## Attribution

AXIOM builds on the original Rulebook RAG chatbot and bundled rulebook from [Tushar Bhojwani’s rulebook_py repository](https://github.com/tusharrr5/rulebook_py).
