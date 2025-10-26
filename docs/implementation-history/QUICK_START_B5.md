# B5 Quick Start Guide

## 1. Setup Environment

```bash
cd /home/sohiyel/Projects/jobcopilot/backend

# Add to .env (if not already present)
cat >> .env << 'EOF'
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_JWT_SECRET=your-jwt-secret
SUPABASE_SERVICE_ROLE_KEY=your-service-role-key
OPENAI_API_KEY=sk-...
STORAGE_BUCKET=letters
EOF

# Install dependencies
pip install -r requirements.txt

# Run migrations
alembic upgrade head
```

## 2. Start Services

### Terminal 1: Backend API
```bash
cd /home/sohiyel/Projects/jobcopilot/backend
uvicorn api.main:app --reload --port 8001
```

### Terminal 2: Ingestion Worker
```bash
cd /home/sohiyel/Projects/jobcopilot/backend
python -m app.workers
```

## 3. Test Endpoints

```bash
# Set your JWT token
export JWT_TOKEN="your-jwt-token-here"

# Check usage
curl http://localhost:8001/api/usage \
  -H "Authorization: Bearer $JWT_TOKEN"

# Register upload
curl -X POST http://localhost:8001/api/upload/register \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "file_name": "test.txt",
    "storage_path": "user_id/test.txt",
    "mime": "text/plain",
    "size_bytes": 1024
  }'

# List documents
curl http://localhost:8001/api/documents \
  -H "Authorization: Bearer $JWT_TOKEN"
```

## 4. Expected Flow

1. File uploaded to Supabase Storage → `letters` bucket
2. Frontend calls `/api/upload/register` → Creates document with `status='uploaded'`
3. Worker polls DB → Finds new document
4. Worker downloads from Storage → Parses → Chunks → Embeds
5. Worker saves chunks/embeddings → Updates `status='indexed'`
6. Document ready for RAG retrieval! ✅

## 5. Monitoring

Watch worker logs for:
```
INFO - Found 1 documents to process
INFO - Processing document abc-123: test.txt
INFO - Extracted 500 characters of text
INFO - Generated 2 chunks
INFO - Generated 2 embeddings
INFO - Successfully ingested document abc-123: 2 chunks, 2 embeddings
```

## 6. Troubleshooting

| Issue | Solution |
|-------|----------|
| 401 Unauthorized | Check JWT token is valid |
| 403 Quota exceeded | User reached file limit (5/10/20) |
| 413 Too large | File exceeds 5MB limit |
| Worker not processing | Check SUPABASE_SERVICE_ROLE_KEY and OPENAI_API_KEY |
| Parse error | Verify file is valid PDF/DOCX/TXT |

## 7. Database Queries

```sql
-- Check documents
SELECT id, file_name, status FROM documents;

-- Check chunks count
SELECT document_id, COUNT(*) FROM chunks GROUP BY document_id;

-- Check embeddings dimension
SELECT array_length(embedding, 1) FROM embeddings LIMIT 1;
-- Should return: 1536 (text-embedding-3-small)
```

## 8. Configuration

Worker environment variables:
- `STORAGE_BUCKET` - Supabase bucket name (default: `letters`)
- `WORKER_POLL_INTERVAL` - Seconds between polls (default: `5`)
- `WORKER_BATCH_SIZE` - Max documents per cycle (default: `10`)

File size/type limits (from `config.yaml`):
- `max_upload_mb: 5`
- `allowed_mime: [pdf, docx, txt]`

RAG settings (from `config.yaml`):
- `chunk_size: 800` tokens
- `chunk_overlap: 120` tokens
- `embed: text-embedding-3-small`

## 9. File Structure

```
backend/
├── api/routes/upload.py          # Upload & document endpoints
├── app/
│   ├── core/
│   │   ├── auth.py                # JWT verification
│   │   ├── config.py              # Config loader
│   │   └── supabase.py            # Storage client ✨ NEW
│   ├── db/
│   │   ├── models.py              # Document, Chunk, Embedding
│   │   └── queries.py             # Usage queries
│   └── workers/                   # ✨ NEW
│       ├── __init__.py
│       ├── __main__.py            # Entry point
│       ├── file_parsers.py        # PDF/DOCX/TXT parsers
│       └── ingest_worker.py       # Main worker logic
└── tests/
    └── test_upload_integration.py # B5 tests ✨ NEW
```

## 10. Next: Deploy to Railway

```bash
# Railway worker service configuration
# Build Command: pip install -r requirements.txt
# Start Command: python -m backend.app.workers

# Environment Variables:
# - DATABASE_URL (Railway PostgreSQL)
# - SUPABASE_URL
# - SUPABASE_SERVICE_ROLE_KEY
# - OPENAI_API_KEY
# - STORAGE_BUCKET=letters
# - WORKER_POLL_INTERVAL=5
# - WORKER_BATCH_SIZE=10
```

Happy testing! 🚀
