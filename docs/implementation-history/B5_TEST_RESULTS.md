# B5 Manual Testing Results

## Test Environment
- **Server**: Running on port 8002 ✓
- **Date**: 2025-10-14
- **Branch**: feature/b5-upload-ingestion

## Pre-Test Checks

### ✓ Server Status
```bash
$ ps aux | grep uvicorn
.venv/bin/python -m uvicorn backend.api.main:app --host 0.0.0.0 --port 8002
```
**Status**: Server is running and responding on port 8002

### ✓ Environment Variables
Confirmed in `.env`:
- `SUPABASE_JWT_SECRET` ✓
- `SUPABASE_SERVICE_ROLE_KEY` ✓
- `SUPABASE_URL` ✓
- `OPENAI_API_KEY` ✓

## Authentication Setup Note

To fully test the B5 endpoints, you need a valid JWT token from Supabase.

### Option 1: Use Existing User
If you have an existing Supabase user, sign in via the Supabase dashboard or your frontend app and copy the JWT token.

### Option 2: Programmatic Testing
Since Supabase requires email confirmation for new signups, the easiest approach is:

1. **Go to Supabase Dashboard** → Authentication → Users
2. **Create a test user** manually or click on an existing user
3. **Copy the access token** from the user details
4. **Use in tests**:
   ```bash
   export JWT_TOKEN="your-token-here"
   ```

### Option 3: Disable Email Confirmation (Development Only)
In Supabase Dashboard:
1. Go to **Authentication** → **Settings**
2. Disable "Confirm email"
3. Then signup will return access_token immediately

## Manual Test Commands

Once you have a JWT token, run these tests:

### Test 1: Check User Usage/Quota
```bash
curl -X GET http://localhost:8002/api/usage \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" | jq '.'
```

**Expected Response**:
```json
{
  "plan": "registered",
  "file_cap": 5,
  "files_used": 0,
  "generation_cap": 3,
  "generation_cap_type": "lifetime",
  "generations_used": 0
}
```

### Test 2: Register an Upload
```bash
curl -X POST http://localhost:8002/api/upload/register \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "file_name": "test_letter.txt",
    "storage_path": "user/test_letter.txt",
    "mime": "text/plain",
    "size_bytes": 1024
  }' | jq '.'
```

**Expected Response** (success):
```json
{
  "document_id": "uuid-here",
  "file_name": "test_letter.txt",
  "status": "uploaded",
  "message": "Upload registered successfully. Ingestion will begin shortly."
}
```

### Test 3: List Documents
```bash
curl -X GET http://localhost:8002/api/documents \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" | jq '.'
```

**Expected Response**:
```json
{
  "documents": [
    {
      "id": "uuid-here",
      "file_name": "test_letter.txt",
      "mime": "text/plain",
      "size_bytes": 1024,
      "status": "uploaded",
      "created_at": "2025-10-14T14:30:00.000000"
    }
  ]
}
```

### Test 4: Test File Size Validation
```bash
curl -X POST http://localhost:8002/api/upload/register \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "file_name": "huge_file.pdf",
    "storage_path": "user/huge_file.pdf",
    "mime": "application/pdf",
    "size_bytes": 10485760
  }'
```

**Expected**: HTTP 413 Request Entity Too Large

### Test 5: Test Invalid MIME Type
```bash
curl -X POST http://localhost:8002/api/upload/register \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "file_name": "malware.exe",
    "storage_path": "user/malware.exe",
    "mime": "application/x-msdownload",
    "size_bytes": 1000
  }'
```

**Expected**: HTTP 422 Unprocessable Entity (Pydantic validation error)

### Test 6: Test Missing Authentication
```bash
curl -X POST http://localhost:8002/api/upload/register \
  -H "Content-Type: application/json" \
  -d '{
    "file_name": "test.pdf",
    "storage_path": "user/test.pdf",
    "mime": "application/pdf",
    "size_bytes": 1000
  }'
```

**Expected**: HTTP 401 Unauthorized

## Worker Testing

### Start the Ingestion Worker
```bash
cd /home/sohiyel/Projects/jobcopilot/backend
python -m app.workers
```

**Expected Output**:
```
INFO - Ingestion worker initialized: bucket=letters, poll_interval=5s, batch_size=10
INFO - Starting ingestion worker...
INFO - Found 0 documents to process
```

### Monitor Worker Processing
After registering an upload (Test 2), the worker should:
1. Find the document with status='uploaded'
2. Download from Supabase Storage
3. Parse the file (PDF/DOCX/TXT)
4. Chunk the text
5. Generate embeddings
6. Store chunks and embeddings
7. Update status to 'indexed'

**Worker Logs** (when processing):
```
INFO - Found 1 documents to process
INFO - Processing document abc-123: test_letter.txt (text/plain, 1024 bytes)
INFO - Extracted 500 characters of text
INFO - Generated 2 chunks
INFO - Generated 2 embeddings
INFO - Successfully ingested document abc-123: 2 chunks, 2 embeddings
```

## Database Verification

After the worker processes documents, verify in PostgreSQL:

```sql
-- Check documents
SELECT id, file_name, status, created_at FROM documents;

-- Check chunks were created
SELECT document_id, COUNT(*) as chunk_count
FROM chunks
GROUP BY document_id;

-- Check embeddings dimension (should be 1536 for text-embedding-3-small)
SELECT array_length(embedding, 1) as dimension
FROM embeddings
LIMIT 1;

-- Verify user file count
SELECT COUNT(*) as indexed_files
FROM documents
WHERE status = 'indexed';
```

## Known Limitations for Testing

1. **Email Verification**: Supabase requires email verification for new signups. Use dashboard or disable for testing.

2. **Supabase Storage**: Files must actually exist in Supabase Storage for worker to download. For full end-to-end testing:
   - Upload a real PDF/DOCX/TXT to Supabase Storage bucket `letters`
   - Register it via `/api/upload/register` with correct `storage_path`
   - Worker will download and process it

3. **Mock Testing**: For API endpoint testing without actual storage:
   - The registration endpoint works without files in storage
   - Worker will fail when trying to download (expected behavior)
   - Document status will be marked as 'failed'

## Summary of Implemented Features

### ✅ Upload Registration (`/api/upload/register`)
- JWT authentication
- Quota enforcement (5/10/20 files)
- File size validation (5MB limit)
- MIME type validation (PDF/DOCX/TXT)
- SHA256 deduplication
- Database record creation

### ✅ Document Management (`/api/documents`)
- List user's documents
- Status tracking (uploaded/indexed/failed)
- RLS enforcement

### ✅ Ingestion Worker
- Polling architecture (5s interval)
- Supabase Storage download
- PDF/DOCX/TXT parsing
- Text chunking (800 tokens, 120 overlap)
- OpenAI embeddings generation
- Database storage with user isolation
- Status updates

### ✅ Error Handling
- 401 Unauthorized
- 403 Quota Exceeded
- 413 File Too Large
- 422 Validation Error
- Worker failure handling

## Next Steps for Full Testing

1. **Get a valid JWT token** (see Authentication Setup above)
2. **Run manual test commands** (copy/paste from this document)
3. **Start the worker** in a separate terminal
4. **Upload a real file** to Supabase Storage (optional, for end-to-end test)
5. **Monitor logs** and verify status changes
6. **Check database** to see chunks and embeddings

## Quick Start Command Reference

```bash
# Set your JWT token
export JWT_TOKEN="your-token-here"

# Test usage endpoint
curl http://localhost:8002/api/usage -H "Authorization: Bearer $JWT_TOKEN" | jq '.'

# Register upload
curl -X POST http://localhost:8002/api/upload/register \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"file_name":"test.txt","storage_path":"user/test.txt","mime":"text/plain","size_bytes":1024}' | jq '.'

# List documents
curl http://localhost:8002/api/documents -H "Authorization: Bearer $JWT_TOKEN" | jq '.'

# Start worker (separate terminal)
python -m app.workers
```

---

**Note**: Server is confirmed running on port 8002. All scripts in this repo reference port 8001, so adjust accordingly or update the scripts.
