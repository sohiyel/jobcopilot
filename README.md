# JobCopilot

A single-page web application that helps users generate personalized motivation letters by leveraging their prior writing samples through RAG (Retrieval-Augmented Generation). Users can upload their previous motivation letters, paste a job description, and get a tailored motivation letter that matches their writing style without inventing new experiences.

Built with FastAPI (Python), React + TypeScript, Supabase (Auth + Storage + Postgres + pgvector), and OpenAI. The project architecture is documented in [PRD.md](PRD.md).

## Features

🎯 **User Authentication** - Secure sign up/login via Supabase Auth
📄 **Document Upload** - Support for PDF, DOCX, and TXT files with size limits
🔍 **RAG-Powered Generation** - Retrieves relevant content from your uploads to generate personalized letters
📊 **Plan-Based Quotas** - Registered (5 files, 3 generations), Subscribed (10 files, 30/month), Premium (20 files, unlimited with rate limit)
💾 **Multi-Format Download** - Get your motivation letter as TXT or PDF
🔒 **Row-Level Security** - Strict data isolation per user with Supabase RLS
📈 **Observability** - LangSmith tracing for generation pipeline monitoring
⚙️ **Config-Driven** - All limits and settings configurable via `config.yaml` with env overrides

## Prerequisites

- **Python** 3.11 or higher
- **Node.js** 20 or higher
- **Docker** and Docker Compose
- **Git**
- **Supabase** project with pgvector enabled

## Quickstart

```bash
# 1. Clone and setup
git clone <repository-url>
cd jobcopilot
make setup   # Install dependencies and set up pre-commit hooks

# 2. Configure environment
cp .env.example .env
# Edit .env with your API keys:
# - OPENAI_API_KEY (required)
# - SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY (required for backend)
# - VITE_SUPABASE_URL, VITE_SUPABASE_ANON_KEY (required for frontend auth)
# - VITE_API_BASE_URL (default: http://localhost:8001)
# - VITE_MAX_UPLOAD_MB (default: 5)
# - LANGSMITH_API_KEY (optional, for observability)

# 3. Configure plans and limits (optional)
# Edit config.yaml to customize plan quotas, file size limits, RAG settings, etc.

# 4. Start the stack
make dev     # Launch backend, frontend, and databases

# Or run services separately:
make dev-backend   # Backend only (requires databases running)
make dev-frontend  # Frontend only

# 5. Access the application
# - Frontend: http://localhost:5173
# - Backend API: http://localhost:8001
# - API Docs: http://localhost:8001/docs

# 6. Run tests and linting
make test    # Run all tests
make fmt     # Format code
make lint    # Run all linters
```

For detailed instructions, see [docs/Setup.md](docs/Setup.md).

## Architecture

JobCopilot follows a modular architecture with clear separation between frontend, backend API, and background worker:

```
┌─────────────────────────────────────────────────────────────────────────┐
│                      Frontend (React + TS)                              │
│                    http://localhost:5173                                │
│   ┌──────────────┐  ┌──────────────┐  ┌──────────────┐                │
│   │Upload Panel  │  │ Job Desc     │  │ Result/      │                │
│   │(PDF/DOCX/TXT)│  │ Input        │  │ Download     │                │
│   └──────────────┘  └──────────────┘  └──────────────┘                │
│   Plan Badge: Registered (5 files, 3 gens) | Usage Counters            │
└─────────────────────────────────────────────────────────────────────────┘
                                 │
                                 ▼ HTTP/JSON (Supabase Auth JWT)
┌─────────────────────────────────────────────────────────────────────────┐
│                      Backend API (FastAPI)                              │
│                    http://localhost:8001                                │
│   ┌──────────────────────────────────────────────────────────────────┐ │
│   │  /api/upload/register  /api/generate  /api/usage                 │ │
│   │  /api/generations/{id}/txt  /api/generations/{id}/pdf            │ │
│   └──────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────┘
                 │                                    │
                 ▼                                    ▼
┌─────────────────────────────┐      ┌─────────────────────────────┐
│   Background Worker         │      │  Supabase Services          │
│   (Ingestion + PDF Export)  │      │  - Auth (JWT)               │
│   - Parse docs (PDF/DOCX)   │      │  - Storage (files)          │
│   - Chunk text              │      │  - Postgres + pgvector      │
│   - Generate embeddings     │      │  - RLS policies             │
│   - Store vectors           │      └─────────────────────────────┘
└─────────────────────────────┘
                 │
     ┌───────────┼───────────┐
     ▼           ▼           ▼
┌─────────┐ ┌────────┐ ┌──────────────┐
│ OpenAI  │ │  RAG   │ │ Observability│
│Embedding│ │ Vector │ │  (LangSmith) │
│+ Chat   │ │ Search │ │              │
└─────────┘ └────────┘ └──────────────┘
```

### Request Flow

**Upload Flow:**
1. User uploads PDF/DOCX/TXT → Frontend validates file type/size
2. Frontend calls `/api/upload/register` → Backend checks quota and creates `documents` row
3. Backend returns signed Supabase Storage URL → Frontend uploads file
4. Worker polls for `status='uploaded'` documents
5. Worker downloads → parses → chunks → embeds → stores vectors → marks `status='indexed'`

**Generation Flow:**
1. User pastes job description → Frontend calls `/api/generate`
2. Backend enforces plan quotas and rate limits
3. RAG retrieval: Top-k vector search over user's indexed documents
4. Style-aware prompt construction with guardrails (no invented facts)
5. OpenAI chat completion (400-600 words)
6. Store generation + create PDF → Upload to Supabase Storage
7. Return text + signed PDF URL to frontend

## Repository Layout

```
jobcopilot/
├── backend/                 # Python backend
│   ├── app/
│   │   ├── api/             # FastAPI routes
│   │   │   ├── routes/      # /upload, /generate, /usage, /downloads
│   │   │   └── schemas/     # Pydantic request/response models
│   │   ├── core/            # Config, auth, rate limiting
│   │   ├── db/              # Database models and queries
│   │   ├── rag/             # Ingestion, retrieval, generation, PDF export
│   │   ├── workers/         # Background worker (file parsing, ingestion)
│   │   └── main.py          # FastAPI app entry point
│   ├── alembic/             # Database migrations
│   ├── tests/               # Unit and integration tests
│   └── Dockerfile           # Backend Docker image
├── frontend/                # React + TypeScript frontend
│   ├── src/
│   │   ├── components/      # Upload panel, job input, result display
│   │   ├── pages/           # Main /app route
│   │   └── lib/             # Supabase client, API client
│   └── tests/               # Component tests
├── infra/                   # Infrastructure
│   ├── docker/              # Dockerfiles
│   ├── compose/             # docker-compose configurations
│   └── supabase/            # Supabase migrations and policies
├── docs/                    # Documentation
│   ├── Setup.md             # Detailed setup instructions
│   ├── Deploy.md            # Production deployment guide
│   ├── Security.md          # Security features and RLS
│   └── Observability.md     # LangSmith monitoring
├── config.yaml              # Plan quotas, upload limits, RAG settings
├── Makefile                 # Development commands
├── PRD.md                   # Product requirements document
├── CHANGELOG.md             # Version history
└── .env.example             # Environment variable template
```

## API Reference

All endpoints require Supabase Auth JWT (except `/status`).

### Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/status` | Health check |
| `POST` | `/api/upload/register` | Register a document upload (validates quota, creates DB row) |
| `GET` | `/api/usage` | Get user's plan and current usage counters |
| `POST` | `/api/generate` | Generate motivation letter from job description |
| `GET` | `/api/generations/{id}/txt` | Download generation as plain text |
| `GET` | `/api/generations/{id}/pdf` | Download generation as PDF |

### Request/Response Examples

**`POST /api/upload/register`**
```json
// Request
{
  "file_name": "motivation_letter_2024.pdf",
  "mime_type": "application/pdf",
  "size_bytes": 1048576
}

// Response
{
  "document_id": "uuid",
  "upload_url": "https://supabase.co/storage/...",
  "status": "uploaded"
}
```

**`POST /api/generate`**
```json
// Request
{
  "job_title": "Senior Software Engineer",
  "job_description": "We are looking for...",
  "additional_context": "Focus on backend experience"
}

// Response
{
  "generation_id": "uuid",
  "output_text": "Dear Hiring Manager...",
  "pdf_url": "https://supabase.co/storage/...",
  "model": "gpt-4o-mini",
  "prompt_tokens": 1200,
  "completion_tokens": 450
}
```

**`GET /api/usage`**
```json
// Response
{
  "plan": "registered",
  "files_used": 3,
  "files_limit": 5,
  "generations_used": 1,
  "generations_limit": 3,
  "generations_cap_type": "lifetime"
}
```

## Configuration

JobCopilot uses a **two-layer configuration system**:

1. **Base configuration** from `config.yaml` (plans, upload limits, RAG settings, models)
2. **Environment variable overrides** (prefixed with `JC_`)

### Config File (`config.yaml`)

```yaml
plans:
  registered:
    file_cap: 5
    generation_cap_type: "lifetime"
    generation_cap: 3
    rpm: 0

  subscribed:
    file_cap: 10
    generation_cap_type: "monthly"
    generation_cap: 30
    rpm: 0

  premium:
    file_cap: 20
    generation_cap_type: "none"
    generation_cap: null
    rpm: 1  # 1 generation per minute

uploads:
  max_upload_mb: 5
  allowed_mime:
    - application/pdf
    - application/vnd.openxmlformats-officedocument.wordprocessingml.document
    - text/plain

rag:
  chunk_size: 800
  chunk_overlap: 120
  top_k: 12

models:
  embed: text-embedding-3-small
  chat: gpt-4o-mini
```

### Environment Variable Overrides

Override any `config.yaml` setting with `JC_*` prefixed environment variables:

```bash
# Plan settings
JC_PLANS_REGISTERED_FILE_CAP=10
JC_PLANS_PREMIUM_RPM=2

# Upload settings
JC_UPLOADS_MAX_UPLOAD_MB=10

# RAG settings
JC_RAG_CHUNK_SIZE=1000
JC_RAG_TOP_K=15

# Model settings
JC_MODELS_CHAT=gpt-4o
```

### Core Infrastructure Configuration

Create a `.env` file from `.env.example`:

```bash
cp .env.example .env
```

**Required Environment Variables:**

| Variable | Description | Required |
|----------|-------------|----------|
| `OPENAI_API_KEY` | OpenAI API key for embeddings and chat | Yes |
| `SUPABASE_URL` | Supabase project URL (backend) | Yes |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase service role key (backend) | Yes |
| `VITE_SUPABASE_URL` | Supabase project URL (frontend) | Yes |
| `VITE_SUPABASE_ANON_KEY` | Supabase anonymous/public key (frontend) | Yes |
| `VITE_API_BASE_URL` | Backend API base URL | No (default: `http://localhost:8001`) |
| `VITE_MAX_UPLOAD_MB` | Max file upload size in MB | No (default: `5`) |
| `CONFIG_PATH` | Path to config.yaml | No (default: `config.yaml`) |
| `LANGSMITH_API_KEY` | LangSmith API key (for observability) | No |
| `LANGSMITH_PROJECT_NAME` | LangSmith project name | No |
| `LANGSMITH_TRACING_ENABLED` | Enable LangSmith tracing | No |

## Deployment

JobCopilot is designed for deployment with:
- **Frontend:** Vercel (auto-deploy from `main` branch)
- **Backend:** Railway (two services from same repo)
  - `api` service: FastAPI HTTP server
  - `worker` service: Background ingestion and PDF export
- **Database & Storage:** Supabase (Postgres + pgvector + Auth + Storage)

### Railway Deployment

1. **Create Railway Project** in EU-West (Amsterdam) region
2. **Add Service: API**
   - Link GitHub repo
   - Dockerfile: `infra/docker/Dockerfile.backend`
   - Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Set environment variables (see Configuration section)
3. **Add Service: Worker**
   - Same repo/Dockerfile
   - Start command: `python -m app.workers.ingest_worker`
   - Same environment variables
4. **Enable auto-deploy on push to `main`**

### Vercel Deployment

1. **Connect GitHub repo** to Vercel
2. **Set root directory:** `frontend/`
3. **Set environment variables:** `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, `VITE_API_BASE_URL`, `VITE_MAX_UPLOAD_MB`
4. **Deploy** (auto-deploy on `main` branch push)

### Supabase Setup

1. **Create Supabase project** with Region: EU-West
2. **Enable pgvector extension:**
   ```sql
   CREATE EXTENSION IF NOT EXISTS vector;
   ```
3. **Run migrations:**
   ```bash
   # Using GitHub Actions (recommended)
   # See .github/workflows/supabase-migrate.yml

   # Or manually:
   supabase link --project-ref YOUR_PROJECT_REF
   supabase db push
   ```
4. **Create Storage bucket:** `letters` with RLS policies
5. **Copy credentials** to `.env` and Railway/Vercel environment variables

For complete deployment instructions, see [docs/Deploy.md](docs/Deploy.md).

## Troubleshooting

### Common Issues

#### "Missing Supabase environment variables" Error

**Symptom**: Frontend shows error about missing Supabase configuration

**Solutions**:
1. Ensure `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` are in root `.env`
2. Restart containers: `make down && make up`
3. Verify variables are loaded: `docker compose logs frontend`

#### Backend Won't Start

**Symptom**: Backend container exits immediately

**Solutions**:
```bash
# Check port availability
lsof -i :8001

# Verify database is running
docker compose ps db

# Check backend logs
docker compose logs backend
```

#### Frontend Can't Connect to Backend

**Symptom**: CORS errors or 404s in browser console

**Solutions**:
```bash
# Verify backend is running
curl http://localhost:8001/status

# Check CORS configuration includes http://localhost:5173

# Restart services
docker compose restart backend frontend
```

#### Worker Not Processing Files

**Symptom**: Documents stuck in `uploaded` status

**Solutions**:
```bash
# Check worker logs
docker compose logs worker

# Verify worker is running
docker compose ps worker

# Check Supabase Storage access (signed URLs working)

# Manually trigger worker
docker compose restart worker
```

#### Generation Quota Exceeded

**Symptom**: "Quota exceeded" error on `/api/generate`

**Solutions**:
- Check usage: `GET /api/usage`
- For `registered` plan: 3 lifetime generations
- For `subscribed` plan: 30 per calendar month
- For `premium` plan: Unlimited but rate limited to 1/min
- Update plan in database `profiles.plan` column

For more troubleshooting, see:
- [docs/Setup.md](docs/Setup.md#troubleshooting)
- [docs/Deploy.md](docs/Deploy.md#troubleshooting)
- [docs/Security.md](docs/Security.md)

## Documentation

Comprehensive guides are available in the `/docs` directory:

- **[PRD.md](PRD.md)** - Full product requirements and implementation guide
- **[Setup.md](docs/Setup.md)** - Detailed installation and configuration
- **[Deploy.md](docs/Deploy.md)** - Production deployment guide
- **[Security.md](docs/Security.md)** - RLS, PII redaction, security best practices
- **[Observability.md](docs/Observability.md)** - LangSmith monitoring setup

## Contributing

1. Fork the repository and branch from `main`
2. Keep commits small and meaningful; follow Conventional Commits
3. Ensure `make lint`, `make test`, and `make build` pass before opening a PR
4. Run `pre-commit` locally to catch formatting issues early
5. Request a review; CI must be green prior to merging

## License

This project is licensed under the MIT License. See `LICENSE` for details.
