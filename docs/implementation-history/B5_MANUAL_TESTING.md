# B5 Manual Testing Guide

This guide provides step-by-step instructions for manually testing the B5 upload and ingestion features.

## Prerequisites

1. **Environment Setup**
   ```bash
   cd /home/sohiyel/Projects/jobcopilot/backend

   # Ensure .env file has required variables
   cat >> .env << 'EOF'
   # Add these if not present:
   SUPABASE_URL=https://your-project.supabase.co
   SUPABASE_JWT_SECRET=your-jwt-secret-here
   SUPABASE_SERVICE_ROLE_KEY=your-service-role-key-here
   OPENAI_API_KEY=your-openai-api-key-here
   STORAGE_BUCKET=letters
   EOF
   ```

2. **Install Dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Run Database Migration**
   ```bash
   alembic upgrade head
   ```

## Test 1: Start the Backend Server

```bash
cd /home/sohiyel/Projects/jobcopilot/backend
uvicorn api.main:app --reload --port 8001
```

Expected output:
```
INFO:     Uvicorn running on http://127.0.0.1:8001
INFO:     Application startup complete
```

Keep this terminal running.

## Test 2: Get a Valid JWT Token

You need a valid Supabase JWT token for testing. Two options:

### Option A: Using Supabase Dashboard
1. Go to your Supabase project dashboard
2. Navigate to **Authentication** > **Users**
3. Click on a test user (or create one)
4. Copy their JWT token

### Option B: Using curl to sign up/in
```bash
# Sign up a test user
curl -X POST 'https://your-project.supabase.co/auth/v1/signup' \
  -H "apikey: your-anon-key" \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "password": "testpassword123"
  }'

# Sign in to get token
curl -X POST 'https://your-project.supabase.co/auth/v1/token?grant_type=password' \
  -H "apikey: your-anon-key" \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "password": "testpassword123"
  }'
```

Save the `access_token` from the response.

### Option C: Mock Token for Local Testing (Development Only)

If you just want to test locally without Supabase auth, temporarily modify the endpoint to skip auth:

```bash
# Create a test script that bypasses auth
export JWT_TOKEN="your-token-here"
```

## Test 3: Check User Usage/Quota

```bash
curl -X GET http://localhost:8001/api/usage \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json"
```

Expected response:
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

## Test 4: Upload a File to Supabase Storage

First, you need to actually upload a file to Supabase Storage. You can do this via:

### Option A: Supabase Dashboard
1. Go to **Storage** in Supabase Dashboard
2. Create a bucket named `letters` (if not exists)
3. Set it to **Public** or configure RLS
4. Upload a test PDF/DOCX/TXT file
5. Note the file path (e.g., `user_id/test_letter.pdf`)

### Option B: Using Supabase JS Client (Frontend)
```javascript
const { data, error } = await supabase.storage
  .from('letters')
  .upload('user_id/test_letter.pdf', file)
```

### Option C: Create Test Files Locally

```bash
# Create a test text file
cat > /tmp/test_letter.txt << 'EOF'
Dear Hiring Manager,

I am writing to express my strong interest in the Software Engineer position at your company.

With over 5 years of experience in full-stack development, I have developed expertise in:
- Python and FastAPI for backend development
- React and TypeScript for frontend applications
- PostgreSQL and database optimization
- Cloud deployment with AWS and Docker

I am particularly excited about this opportunity because your company's mission aligns perfectly with my career goals.

I look forward to discussing how my skills and experience can contribute to your team.

Best regards,
John Doe
EOF

# For testing, you can also create a simple PDF
echo "Test motivation letter content" > /tmp/test.txt
```

## Test 5: Register the Upload

Now register the file that you uploaded to Supabase Storage:

```bash
curl -X POST http://localhost:8001/api/upload/register \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "file_name": "test_letter.txt",
    "storage_path": "user_id/test_letter.txt",
    "mime": "text/plain",
    "size_bytes": 1024
  }'
```

Expected response (success):
```json
{
  "document_id": "123e4567-e89b-12d3-a456-426614174000",
  "file_name": "test_letter.txt",
  "status": "uploaded",
  "message": "Upload registered successfully. Ingestion will begin shortly."
}
```

Expected response (quota exceeded):
```json
{
  "detail": "File quota exceeded. Your registered plan allows 5 files, you have 5."
}
```

Expected response (duplicate):
```json
{
  "document_id": "123e4567-e89b-12d3-a456-426614174000",
  "file_name": "test_letter.txt",
  "status": "uploaded",
  "message": "File already exists (duplicate detected)"
}
```

## Test 6: List Your Documents

```bash
curl -X GET http://localhost:8001/api/documents \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json"
```

Expected response:
```json
{
  "documents": [
    {
      "id": "123e4567-e89b-12d3-a456-426614174000",
      "file_name": "test_letter.txt",
      "mime": "text/plain",
      "size_bytes": 1024,
      "status": "uploaded",
      "created_at": "2025-10-14T15:30:00.000000"
    }
  ]
}
```

## Test 7: Start the Ingestion Worker

Open a **new terminal** (keep the server running):

```bash
cd /home/sohiyel/Projects/jobcopilot/backend

# Method 1: As a module
python -m app.workers

# OR Method 2: Direct execution
python app/workers/ingest_worker.py
```

Expected output:
```
2025-10-14 15:30:00 - __main__ - INFO - Ingestion worker initialized: bucket=letters, poll_interval=5s, batch_size=10
2025-10-14 15:30:00 - __main__ - INFO - Starting ingestion worker...
2025-10-14 15:30:05 - __main__ - INFO - Found 1 documents to process
2025-10-14 15:30:05 - __main__ - INFO - Processing document 123e4567-e89b-12d3-a456-426614174000: test_letter.txt (text/plain, 1024 bytes)
2025-10-14 15:30:06 - __main__ - INFO - Extracted 500 characters of text
2025-10-14 15:30:06 - __main__ - INFO - Generated 2 chunks
2025-10-14 15:30:07 - __main__ - INFO - Generated 2 embeddings
2025-10-14 15:30:08 - __main__ - INFO - Successfully ingested document 123e4567-e89b-12d3-a456-426614174000: 2 chunks, 2 embeddings
```

## Test 8: Verify Document Status Changed

After the worker processes the document, check the status:

```bash
curl -X GET http://localhost:8001/api/documents \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json"
```

The document status should now be `"indexed"`:
```json
{
  "documents": [
    {
      "id": "123e4567-e89b-12d3-a456-426614174000",
      "file_name": "test_letter.txt",
      "mime": "text/plain",
      "size_bytes": 1024,
      "status": "indexed",
      "created_at": "2025-10-14T15:30:00.000000"
    }
  ]
}
```

## Test 9: Check Database Records

Connect to your PostgreSQL database to verify the chunks and embeddings were stored:

```bash
# Connect to database
psql $DATABASE_URL

# Check documents
SELECT id, file_name, status, created_at FROM documents;

# Check chunks
SELECT id, document_id, chunk_index, LEFT(text, 50) as text_preview
FROM chunks;

# Check embeddings
SELECT id, chunk_id, user_id, array_length(embedding, 1) as dimension
FROM embeddings;

# Verify user's file count
SELECT COUNT(*) FROM documents WHERE user_id = 'your-user-id' AND status = 'indexed';
```

## Test 10: Test Error Scenarios

### Test File Size Limit
```bash
curl -X POST http://localhost:8001/api/upload/register \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "file_name": "huge_file.pdf",
    "storage_path": "user_id/huge_file.pdf",
    "mime": "application/pdf",
    "size_bytes": 10485760
  }'
```

Expected: 413 Request Entity Too Large

### Test Invalid MIME Type
```bash
curl -X POST http://localhost:8001/api/upload/register \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "file_name": "malware.exe",
    "storage_path": "user_id/malware.exe",
    "mime": "application/x-msdownload",
    "size_bytes": 1000
  }'
```

Expected: 422 Unprocessable Entity (Pydantic validation)

### Test Missing Authentication
```bash
curl -X POST http://localhost:8001/api/upload/register \
  -H "Content-Type: application/json" \
  -d '{
    "file_name": "test.pdf",
    "storage_path": "user_id/test.pdf",
    "mime": "application/pdf",
    "size_bytes": 1000
  }'
```

Expected: 401 Unauthorized

## Test 11: Test File Parsers Directly

You can test the file parsers independently:

```bash
# Create a test script
cat > /tmp/test_parsers.py << 'EOF'
from backend.app.workers.file_parsers import parse_file, parse_txt

# Test TXT parsing
content = "Test motivation letter\n\nI am interested in this position.".encode('utf-8')
text = parse_txt(content)
print(f"Parsed text ({len(text)} chars):")
print(text[:100])

# Test general parser
text2 = parse_file(content, "text/plain")
print(f"\nParsed via parse_file: {len(text2)} chars")
EOF

python /tmp/test_parsers.py
```

## Test 12: Monitor Worker Logs

Watch the worker logs for processing information:

```bash
# In the worker terminal, you should see:
# - Polling every 5 seconds
# - Documents found and processed
# - Chunk and embedding counts
# - Status updates (uploaded → indexed)
# - Any errors (parsing failures, API errors, etc.)
```

## Test 13: Test Quota Enforcement

Upload multiple files to test quota limits:

```bash
# Upload 6 files as a 'registered' user (limit is 5)
for i in {1..6}; do
  curl -X POST http://localhost:8001/api/upload/register \
    -H "Authorization: Bearer $JWT_TOKEN" \
    -H "Content-Type: application/json" \
    -d "{
      \"file_name\": \"letter_$i.txt\",
      \"storage_path\": \"user_id/letter_$i.txt\",
      \"mime\": \"text/plain\",
      \"size_bytes\": 1000
    }"
  echo ""
  sleep 1
done
```

The 6th request should fail with 403 Forbidden.

## Test 14: Test Worker Graceful Shutdown

```bash
# In the worker terminal, press Ctrl+C
# You should see:
# INFO - Received shutdown signal 2, stopping worker...
# INFO - Worker interrupted by user
# INFO - Ingestion worker stopped
# INFO - Database connections closed
```

## Test 15: Verify RLS Isolation

Test that users can only see their own documents:

```bash
# Get token for User A
USER_A_TOKEN="token-for-user-a"

# Get token for User B
USER_B_TOKEN="token-for-user-b"

# Upload as User A
curl -X POST http://localhost:8001/api/upload/register \
  -H "Authorization: Bearer $USER_A_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "file_name": "user_a_letter.txt",
    "storage_path": "user_a/letter.txt",
    "mime": "text/plain",
    "size_bytes": 1000
  }'

# List documents as User A (should see 1)
curl -X GET http://localhost:8001/api/documents \
  -H "Authorization: Bearer $USER_A_TOKEN"

# List documents as User B (should see 0, not User A's documents)
curl -X GET http://localhost:8001/api/documents \
  -H "Authorization: Bearer $USER_B_TOKEN"
```

## Troubleshooting

### Issue: "SUPABASE_JWT_SECRET environment variable is required"
**Solution:** Add `SUPABASE_JWT_SECRET` to your `.env` file from Supabase Dashboard → Settings → API → JWT Secret

### Issue: "SUPABASE_SERVICE_ROLE_KEY environment variable is required"
**Solution:** Add `SUPABASE_SERVICE_ROLE_KEY` to your `.env` file from Supabase Dashboard → Settings → API → service_role key

### Issue: Worker can't download files
**Solution:**
1. Check that `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` are set
2. Verify the storage bucket name matches (default: `letters`)
3. Check storage bucket permissions in Supabase Dashboard

### Issue: "No module named 'docx'"
**Solution:** `pip install python-docx`

### Issue: Worker processes documents but status stays 'uploaded'
**Solution:** Check worker logs for errors. Common issues:
- OpenAI API key not set or invalid
- Storage download failed (check bucket permissions)
- Parse errors (check file format)

### Issue: Database connection errors
**Solution:**
1. Run `alembic upgrade head` to ensure migrations are applied
2. Check `DATABASE_URL` in `.env`
3. Verify PostgreSQL is running

## Expected Full Flow

1. ✅ User uploads file to Supabase Storage (via frontend)
2. ✅ Frontend calls `/api/upload/register` with JWT token
3. ✅ Backend validates: size, MIME, quota
4. ✅ Backend creates document record with `status='uploaded'`
5. ✅ Worker polls and finds new document
6. ✅ Worker downloads file from Storage using signed URL
7. ✅ Worker parses file (PDF/DOCX/TXT)
8. ✅ Worker chunks text (800 tokens, 120 overlap)
9. ✅ Worker generates embeddings via OpenAI
10. ✅ Worker stores chunks + embeddings in DB
11. ✅ Worker updates document `status='indexed'`
12. ✅ User sees document as "indexed" in document list
13. ✅ Document is now ready for RAG retrieval in B6

## Next Steps

Once B5 is working, you're ready to:
- Deploy worker to Railway as a background service
- Implement B6 generation endpoint with RAG retrieval
- Test end-to-end flow with real motivation letter files
