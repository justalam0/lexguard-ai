# LexGuard AI — Deployment & Operations Guide

**Prepared by:** Mohd Mehtab Alam  
**Release:** `v1.0.0`

---

## 1. Local Development (Zero Docker Required)
Runs cleanly with SQLite, local/in-memory Qdrant, `TASK_EAGER=true`, and offline deterministic adapters.

### Prerequisites
- Python 3.11+ (tested on Python 3.14.5)
- Node.js 20+ (tested on Node 25.9.0)

### Start Backend
```bash
cp .env.example .env
# Edit SECRET_KEY in .env before any shared deployment.

cd backend
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### Start Frontend (second terminal)
```bash
cd frontend
npm ci
npm run build
npm run dev
```
Open `http://localhost:3000`. API health check: `http://localhost:8000/health`.

---

## 2. Single-Host Docker Compose Deployment
`compose.yaml` starts **PostgreSQL 16**, **Qdrant v1.12.4**, **Redis 7**, **FastAPI backend**, **Celery worker**, and **Next.js frontend**, each with explicit `healthcheck`s.

```bash
# 1. Generate a strong secret (>= 32 chars)
python -c "import secrets; print(secrets.token_urlsafe(48))"

# 2. Configure environment variables
cp .env.example .env
# Set APP_ENV=production, SECRET_KEY=<generated>, POSTGRES_PASSWORD=<strong-pw>,
# CORS_ORIGINS=https://your-domain.example, NEXT_PUBLIC_API_URL=https://api.your-domain.example

# 3. Validate compose config and launch
docker compose config --quiet
docker compose up -d --build

# 4. Run database migrations inside backend container
docker compose exec backend alembic upgrade head

# 5. Verify health
curl -fsS http://127.0.0.1:8000/health
```

> **Note:** On this development machine Docker is not installed locally, so `compose.yaml` and `.github/workflows/ci.yml` were validated structurally via YAML parser and configured for CI (`docker compose config --quiet`). Always run one live `docker compose up --build` rehearsal on your target Linux host before public traffic.

---

## 3. Production Hardening Checklist
- **HTTPS / TLS:** Terminate TLS at Nginx, Caddy, or a cloud load balancer in front of ports `3000` and `8000`. Never expose Postgres (`5432`), Qdrant (`6333`), or Redis (`6379`) to the public internet.
- **Secrets:** Inject `SECRET_KEY`, `POSTGRES_PASSWORD`, `GEMINI_API_KEY`, `NVIDIA_API_KEY`, and `QDRANT_API_KEY` via environment/secret manager. `validate_security_config()` refuses to start in `production` with weak/default `SECRET_KEY` or wildcard CORS.
- **Rate Limiting:** Default in-memory sliding-window limiter protects auth, upload, audit, chat, and report routes on a single replica. Use a Redis-backed limiter for horizontal scaling.
- **Resource Limits:** Add Docker `deploy.resources.limits` (CPU/RAM) for PDF parsing and OCR workers to prevent oversized/adversarial files from exhausting host memory.
- **Optional Live AI Providers:** Set `EMBEDDING_PROVIDER=bge`, `RERANKER_PROVIDER=bge`, `OCR_PROVIDER=auto` (with Tesseract installed), and `LLM_PROVIDER=gemini` or `nvidia` when API keys/GPU are available. Re-index vectors if changing embedding model/dimension.

## 4. Backups & Rollback
- **Database backup:** `docker compose exec postgres pg_dump -U lexguard lexguard > backup_$(date +%F).sql`
- **Private storage backup:** Snapshot the `private_storage` Docker volume (`owners/{owner_id}/docs` and `reports`).
- **Qdrant backup:** Use Qdrant collection snapshots or re-index from PostgreSQL chunks (`POST /documents/{id}/index`).
- **Rollback:**
  1. Keep previous Docker image tag or git commit (`git checkout <prev-tag>`).
  2. Roll back migrations carefully if required (`alembic downgrade <rev>`).
  3. Rebuild/restart containers and verify `/health`.
