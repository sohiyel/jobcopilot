# JobCopilot — MVP PRD (Final)

## 1) Overview & Goals

A **single-page** app that lets users:

* Sign up (Supabase Auth)
* Upload prior motivation letters (**PDF/DOCX/TXT**) with **size limits**
* Paste a new job description
* Generate a new, personalized motivation letter via **RAG** over their own uploads
* **Download as TXT or PDF**

**Plans & quotas (config-driven):**

* **Registered:** up to **5** files, **3** generations (lifetime)
* **Subscribed:** up to **10** files, **30** generations / calendar month
* **Premium:** up to **20** files, **unlimited** generations with **rate limit = 1/min**
* All numeric limits configurable (env + `config.yaml`)

**Reused from `llm-agent-template`:**

* **FastAPI** backend (Python)
* **React + TypeScript** frontend
* **OpenAI** (embeddings + chat), provider replaceable
* **RAG scaffolding** with **pgvector** (already enabled)
* **LangSmith** observability
* **Dockerization**, **Makefile**, linting/tests, baseline CI

---

## 2) Functional Requirements

* **Auth & Isolation:** Supabase Auth; strict **RLS** on all user-scoped tables.
* **Single Page UI:** uploads, job description, generate, result (copy / **.txt** / **.pdf**) + visible counters.
* **Uploads:**

  * Allow **PDF/DOCX/TXT**
  * **Per-file size cap** (default **5 MB**, configurable)
  * Store in Supabase Storage; track metadata in DB
  * Ingestion: parse → normalize → **chunk** → **embed** (OpenAI) → store text + vectors
* **RAG & Generation:**

  * Retrieval over **user’s** vectors; Top-k default **12** (configurable)
  * Generation mirrors user’s style; **no new experiences**
  * ~400–600 words, clear structure (intro → relevant → alignment → close)
* **Quotas & Plans:**

  * File caps: 5 / 10 / 20
  * Generations: 3 lifetime / 30 per month / unlimited with **1 per minute** for Premium
  * Enforced **server-side**
* **Downloads:**

  * Return **.txt**
  * Generate **.pdf** server-side and store (Storage), serve via signed URL
* **Monitoring:**

  * LangSmith traces for ingestion, retrieval, generation, and pdf export

---

## 3) Non-Functional

* **Security:** RLS, service key only on backend; signed URLs; redact PII from logs/traces.
* **Performance targets:** Ingestion <20s for typical files; Generation <20s.
* **Cost control:** `text-embedding-3-small` by default; compact prompts; k=12.
* **Reliability:** Idempotent ingestion via file hash; async worker for ingestion.
* **Rate limiting:** Premium 1/min (configurable); simple Postgres-based check.

---

## 4) Architecture

* **Frontend:** Vercel (React+TS) — single route `/app`
* **Backend:** FastAPI on **Railway** (Docker). **Two services** from same repo:

  * `api` (FastAPI HTTP)
  * `worker` (ingestion & pdf export background loop / task runner)
* **Supabase:** Auth, Storage (`letters`), Postgres + **pgvector** (already enabled), RLS policies
* **LLM:** OpenAI chat (value tier) + `text-embedding-3-small`
* **Observability:** LangSmith SDK

**API (auth-guarded via Supabase JWT):**

* `POST /api/upload/register` → validate plan & size; create `documents` row; return signed upload or accept `storage_path`
* Worker: fetch file → parse → chunk → embed → store → mark `indexed`
* `POST /api/generate` → enforce plan/quotas/rate-limit → retrieve → prompt → OpenAI → persist → return text + signed pdf URL
* `GET /api/usage` → plan & counters
* `GET /api/generations/{id}/txt` and `/pdf` → deliver signed assets/streams

---

## 5) Data Model (build on template)

*(Skip enabling pgvector; it’s already on.)*

**`profiles`**

* `id uuid pk = auth.uid()`
* `plan text check in ('registered','subscribed','premium') default 'registered'`
* `created_at timestamptz`

**`documents`**

* `id uuid pk`, `user_id`, `file_name`, `storage_path`, `mime`, `size_bytes`, `sha256`, `status enum(uploaded|indexed|failed)`, `created_at`

**`chunks`**

* `id uuid pk`, `document_id`, `user_id`, `chunk_index int`, `text`, `created_at`

**`embeddings`**

* `id uuid pk`, `chunk_id`, `user_id`, `embedding vector`, `created_at`

**`generations`**

* `id uuid pk`, `user_id`, `job_title`, `job_description`, `model`, `prompt_tokens`, `completion_tokens`, `output_text`, `pdf_storage_path`, `created_at`

**RLS (sketch):**

```sql
alter table documents   enable row level security;
create policy doc_iso   on documents   for all using (user_id = auth.uid());
alter table chunks      enable row level security;
create policy chk_iso   on chunks      for all using (user_id = auth.uid());
alter table embeddings  enable row level security;
create policy emb_iso   on embeddings  for all using (user_id = auth.uid());
alter table generations enable row level security;
create policy gen_iso   on generations for all using (user_id = auth.uid());
```

**Quotas logic**

* Files used = count of `documents` with `status='indexed'`.
* Generations used:

  * Registered: total count
  * Subscribed: count where `date_trunc('month', created_at) = date_trunc('month', now())`
  * Premium: allowed; **block if** last generation < 60s ago (configurable window)

---

## 6) RAG & Prompting

* **Parsing:** `pypdf`/`pdfminer.six` for PDFs; `python-docx` for DOCX; passthrough for TXT
* **Chunking:** default **800** tokens with **120** overlap (configurable)
* **Embeddings:** `text-embedding-3-small`
* **Retrieval:** cosine similarity, **Top-k=12** (configurable); optional MMR
* **Guardrails:**

  * Style extractor prompt focuses on tone/phrasing (not facts)
  * Optional post-check to drop unsupported claims
* **Prompt core rules:**

  * Mirror tone/style of prior letters
  * **Do not invent** any new experience/skills/roles
  * Align to job description; 400–600 words; clean structure

---

## 7) UI/UX (Single Page)

* **Header:** plan badge + counters: files used/limit; gens used/limit (∞ for Premium)
* **Uploads panel:** drag-drop, allowed types & max size shown, list with status
* **Job panel:** job title (optional), job description textarea, **Generate** (disabled until ≥1 indexed doc)
* **Result panel:** output text + **Copy**, **Download .txt**, **Download .pdf**; note “No new experiences added”

---

## 8) Config (env + `config.yaml`)

```yaml
plans:
  registered: { file_cap: 5,  generation_cap_type: "lifetime", generation_cap: 3,  rpm: 0 }
  subscribed: { file_cap: 10, generation_cap_type: "monthly",  generation_cap: 30, rpm: 0 }
  premium:    { file_cap: 20, generation_cap_type: "none",     generation_cap: null, rpm: 1 }  # 1/min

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
  chat:  gpt-4.1-mini
```

**Frontend env**

* `NEXT_PUBLIC_SUPABASE_URL`
* `NEXT_PUBLIC_SUPABASE_ANON_KEY`
* `NEXT_PUBLIC_MAX_UPLOAD_MB` (for display/validation)

**Backend env**

* `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`
* `OPENAI_API_KEY`, `LANGSMITH_API_KEY` (optional)
* `CONFIG_PATH=config.yaml`

---

## 9) Downloads: PDF

* **Library:** `fpdf2` (pure Python)
* **Layout:** simple header (job title & date), body with wrapped paragraphs, ~1 page
* Save in Storage; store `pdf_storage_path`; provide signed GET

---

## 10) Observability

* LangSmith spans: `ingest.parse`, `ingest.embed`, `rag.retrieve`, `gen.compose`, `gen.openai_call`, `export.pdf`
* Redact raw letter content; log doc IDs/hashes, token counts

---

## 11) Deployment & CD

* **Frontend:** Vercel — connected to repo, auto deploy on `main`
* **Backend:** **Railway** — two services from same repo (Docker)

  * `api` service: FastAPI (exposes `$PORT`)
  * `worker` service: same image, different start command
  * Link repo/branch in Railway dashboard for **auto-deploy on push**
  * Set **Region:** EU-West (e.g., Amsterdam)
  * Set env variables in Railway
* **Supabase migrations:** GitHub Actions job runs **Supabase CLI** on every merge to `main`

---

## 12) Repo Structure

```
jobcopilot/
  apps/
    frontend/                 # React + TS (Vercel)
      src/
        pages/app.tsx
        components/
        lib/supabase.ts
      package.json
    backend/                  # FastAPI (Railway)
      app/
        main.py               # API
        api/
          upload.py
          generate.py
          usage.py
        workers/
          ingest.py           # background ingestion loop
          pdf_export.py
        rag/
          parse.py chunk.py embed.py retrieve.py prompts.py
        core/
          config.py auth.py logging.py rate_limit.py
        db/
          supabase_client.py queries.py
        monitoring/
          langsmith.py
        tests/
      Dockerfile
      pyproject.toml
  infra/
    supabase/
      migrations/
      policies.sql
  .github/
    workflows/
      supabase-migrate.yml    # DB migrations on main
  config.yaml
  Makefile
  README.md
```

---

## 13) Risks & Mitigations

* **Heavy PDF parsing** → fallback “paste text” option in upload modal
* **Timeouts** → Railway worker handles ingestion outside request path
* **Premium abuse** → enforce 1/min in DB transaction; add per-day soft cap later
* **Parsing errors** → mark `failed`, show retry

---

# Step-by-Step Implementation Guide (Branches)

> One branch per step → tests → PR → merge → next.

### B1 — Bootstrap & Config

* Copy/fork template → `jobcopilot`
* Add `config.yaml` + loader (`core/config.py`), env override logic
* Update Makefile (`dev-frontend`, `dev-backend`, `fmt`, `lint`, `test`)
* README overview

**Tests:** config defaults & env override

---

### B2 — DB & RLS (pgvector already enabled)

* Add migrations for `profiles.plan`, `documents`, `chunks`, `embeddings`, `generations`
* Add RLS policies
* (Optional) seed dev fixtures

**Tests:** migrations apply; RLS isolation

---

### B3 — One-Page Frontend

* `/app` route with three panels and header counters
* Supabase Auth (session), client-side file type/size checks
* Wire counters via `/api/usage`

**Tests:** auth guard, UI renders, reject >max size

---

### B4 — Backend Skeleton & Usage

* FastAPI app with Supabase JWT verification
* `/health`, `/api/usage` (reads plan + computes usage)
* LangSmith middleware (stubbed if key missing)

**Tests:** usage reflects DB

---

### B5 — Upload & Ingestion (Railway worker ready)

* `POST /api/upload/register`:

  * Check plan file cap & size
  * Create `documents` row; return signed Storage upload (or accept `storage_path`)
* **Worker (`workers/ingest.py`)**:

  * Poll `documents where status='uploaded'` (or use a lightweight queue row)
  * Download via signed URL → parse → chunk → embed → insert chunks+embeddings → `status='indexed'`
* Dashboard shows status updates

**Tests:** lifecycle from upload → indexed, vectors exist

---

### B6 — Generation, Quotas & Rate-Limit

* `POST /api/generate`:

  * Enforce plan quotas
  * **Premium rate-limit** (DB check: block if `now() - last_generation_at < 60s`; window configurable)
  * Retrieve Top-k; build style-aware, fact-safe prompt; OpenAI call
  * Persist `generations` with token counts
  * Return text + generation ID
* Frontend: textarea, generate, render output

**Tests:** quota edges (5/10/20 files, 3 lifetime, 30/month), RL 1/min

---

### B7 — TXT/PDF Downloads

* `fpdf2` export; upload PDF to Storage; store `pdf_storage_path`
* Endpoints: `/api/generations/{id}/txt` and `/pdf` (signed URLs or stream)
* Frontend: **Download .txt** / **Download .pdf**

**Tests:** PDF generated, readable, small

---

### B8 — Railway & Vercel CD

* **Railway setup (UI):**

  1. Create Project → Region: EU-West (near NL)
  2. Add **Service: API** → link repo; Dockerfile; Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
  3. Add **Service: Worker** → same repo/image; Start: `python -m app.workers.ingest`
  4. Set env vars for both services (Supabase, OpenAI, LangSmith, CONFIG_PATH)
  5. Enable **Auto-deploy on push to main**
* **Vercel:** link `apps/frontend`, set public env, auto-deploy on main
* **Supabase migrations (GitHub Actions):**

  * Workflow `supabase-migrate.yml`:

    * Use Supabase CLI
    * `supabase link --project-ref $SUPABASE_PROJECT_REF`
    * `supabase db push`

**Tests:** deploy smoke test (health, auth, upload, generate)

---

### B9 — Monitoring & Polish

* LangSmith spans: ingestion/retrieval/generation/pdf
* Mask PII; add error tags
* Add simple error toasts + spinners in UI

**Tests:** traces visible; no raw content leaked

---