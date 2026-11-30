# AXIOM deployment

## Local container stack

Use Docker Compose with support for optional `env_file` entries. Start the private workspace from the repository root.

```bash
cp -n backend/.env.example backend/.env
docker compose up --build
```

Open [AXIOM](http://127.0.0.1:5173/). Nginx serves the built frontend and forwards API requests to the private API container. SSE buffering is disabled. The Compose volume `axiom-data` keeps uploads, the SQLite database, Qdrant Local storage, and cached vector and tokenizer data. `axiom-models` stores model weights. Keep the volumes when replacing containers.

For a separate Qdrant server, set `QDRANT_URL=http://qdrant:6333` in `backend/.env` and run `docker compose --profile qdrant up --build`. The server runs on the private Compose network and persists to `qdrant-data`. Pin a tested Qdrant release for a controlled rollout. Configure TLS and credentials for a managed or remote instance. [Qdrant local setup](https://qdrant.tech/documentation/quickstart/), [Qdrant security](https://qdrant.tech/documentation/security/).

When Docker Desktop hosts AXIOM and Ollama runs on the Mac, set `OLLAMA_BASE_URL=http://host.docker.internal:11434` and make the Ollama listener reachable from Docker according to your local networking setup. Keep cloud generation credentials in the backend runtime environment. The API's `/api/v1/health` checks liveness. `/api/v1/ready` checks database and vector storage connectivity.

## Render private assignment demo

[The Render Blueprint](../render.yaml) serves the UI and API together behind a single owner login. It uses Gemini for answers and embeddings and keeps uploaded files, SQLite, and Qdrant Local on a persistent disk. It provisions paid compute and disk storage. [Render pricing](https://render.com/pricing), [Render persistent disks](https://render.com/docs/disks).

Connect the assignment repository in Render, then create a Blueprint from `render.yaml`. Supply `GOOGLE_API_KEY` and set a strong `HOSTED_PASSWORD` in Render's secret fields. The login username is `axiom`. Open the assigned HTTPS URL and upload a PDF from AI Assistant. The hosted service has its own data disk. Google receives the document passages and prompts used for processing. Access to this demo covers the entire workspace, so keep its credentials private.

## Private hosted architecture

On an internal network, deploy a single API worker and keep request routing same-origin through an authenticated gateway. Set `UPLOAD_DIR`, `DATABASE_URL`, `QDRANT_PATH`, `EMBEDDING_CACHE_PATH`, and `TIKTOKEN_CACHE_DIR` to persistent locations. Embedded Qdrant allows one process per path. For managed PostgreSQL, use a SQLAlchemy URL beginning with `postgresql+asyncpg://`. The included schema initializes empty databases with SQLAlchemy. Test backup and restoration for the database, original files, vectors, and model manifests together.

### Vercel frontend

Choose `frontend` as the project root and Vite as the framework. Use `npm ci --include=optional`, `npm run build`, and `dist` as the output directory. The included SPA rewrite handles workspace deep links. The API base is public frontend configuration. Keep `VITE_API_BASE_URL=/api/v1` if an authenticated same-origin gateway handles that path. A Vercel frontend deployment alone can serve the landing page and frontend assets. Connecting it to a remote workspace requires the trusted host, origin, and access controls described below. [Vite on Vercel](https://vercel.com/docs/frameworks/frontend/vite).

### Render backend

Use the repository-root Docker context and `backend/Dockerfile`. A Render Private Service can keep the API on the region's private network. Configure the gateway to authenticate users and forward only trusted traffic. Reserve persistent storage at `/app/data` for the single-instance architecture. For durable multi-instance designs, move uploads to a private object store, metadata to managed PostgreSQL, Qdrant to a managed or private service, and ingestion to durable workers. Keep ready and health probes inside the trusted network. [Render persistent disks](https://render.com/docs/disks), [Render web service configuration](https://render.com/docs/web-services).

## Release gates for shared access

The repository is configured for a single trusted user and loopback origins. Before an internet-accessible release, add server-side authentication and resource ownership, scope document and vector queries by that ownership, and test isolation across accounts. Update the host and CORS policy for the verified gateway. Add a durable worker queue, deployment migrations and rollback, backups, secret rotation, and production monitoring. Review the dependency licenses and the original rulebook and source redistribution rights before publishing artifacts. Hosting changes and container builds require verification in the target environment.

## Migrate from the CLI

1. Keep the original PDF in its authorized location.
2. Upload it to AXIOM using Knowledge Base.
3. Test Semantic preview if you want the original 90th-percentile breakpoint convention, then build a fresh index.
4. Use the selected Qdrant index in the assistant. For an in-memory comparison, create a FAISS dense baseline evaluation using the same stored embeddings.

The original baseline is identifiable at Git commit `23e76f3`. Build indexes from the original document, since the CLI FAISS cache used a pickle metadata store and did not record the workspace's versioned source spans.
