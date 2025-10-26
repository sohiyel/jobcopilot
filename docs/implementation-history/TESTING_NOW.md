# 🚀 Test B5 Right Now - 3 Simple Steps

Since you already have `SUPABASE_JWT_SECRET` configured, you're ready to test!

## Step 1: Get a JWT Token (1 minute)

```bash
cd /home/sohiyel/Projects/jobcopilot/backend

# Option A: Get token for existing user
./scripts/get_jwt_token.sh your-email@example.com your-password

# Option B: Create new test user and get token
./scripts/get_jwt_token.sh test@example.com testpassword123

# The token will be saved to .jwt_token and displayed
```

Then export it:
```bash
export JWT_TOKEN=$(cat .jwt_token)
```

## Step 2: Start Services (30 seconds)

```bash
cd /home/sohiyel/Projects/jobcopilot/backend

# Start both backend API and ingestion worker
./scripts/start_all.sh
```

You should see:
```
✓ Backend started successfully
  URL: http://localhost:8001
  Docs: http://localhost:8001/docs

✓ Worker started successfully
  Logs: tail -f logs/worker.log

=== All services started successfully! ===
```

## Step 3: Run Tests (1 minute)

```bash
cd /home/sohiyel/Projects/jobcopilot/backend

# Run automated tests
./scripts/test_b5.sh
```

You'll see tests for:
- ✅ Server connectivity
- ✅ User quota/usage
- ✅ Upload registration
- ✅ Document listing
- ✅ File size validation
- ✅ MIME type validation

---

## What You Should See

### Backend Logs (`tail -f logs/backend.log`):
```
INFO:     Uvicorn running on http://127.0.0.1:8001
INFO:     Application startup complete
INFO:     Database tables initialized
```

### Worker Logs (`tail -f logs/worker.log`):
```
INFO - Ingestion worker initialized: bucket=letters, poll_interval=5s
INFO - Starting ingestion worker...
INFO - Found 1 documents to process
INFO - Processing document abc-123: test.txt
INFO - Successfully ingested document abc-123: 2 chunks, 2 embeddings
```

---

## Quick Commands Reference

### Start/Stop
```bash
# Start all services
./scripts/start_all.sh

# Stop all services
./scripts/stop_all.sh

# Or manually
kill $(cat .pids)
```

### Testing
```bash
# Get JWT token
./scripts/get_jwt_token.sh test@example.com password123
export JWT_TOKEN=$(cat .jwt_token)

# Run automated tests
./scripts/test_b5.sh

# Or manual tests
curl http://localhost:8001/api/usage \
  -H "Authorization: Bearer $JWT_TOKEN"

curl -X POST http://localhost:8001/api/upload/register \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "file_name": "test.txt",
    "storage_path": "test/test.txt",
    "mime": "text/plain",
    "size_bytes": 1024
  }'

curl http://localhost:8001/api/documents \
  -H "Authorization: Bearer $JWT_TOKEN"
```

### View Logs
```bash
# Backend logs
tail -f logs/backend.log

# Worker logs
tail -f logs/worker.log

# Both logs (split terminal)
tail -f logs/backend.log | grep -i "upload\|document" &
tail -f logs/worker.log
```

---

## Troubleshooting

### Issue: "Connection refused"
```bash
# Check if services are running
ps aux | grep uvicorn
ps aux | grep "app.workers"

# Restart services
./scripts/stop_all.sh
./scripts/start_all.sh
```

### Issue: "401 Unauthorized"
```bash
# Get fresh JWT token
./scripts/get_jwt_token.sh your-email@example.com your-password
export JWT_TOKEN=$(cat .jwt_token)

# Verify token works
curl http://localhost:8001/api/usage \
  -H "Authorization: Bearer $JWT_TOKEN"
```

### Issue: Worker not processing
```bash
# Check worker logs
tail -f logs/worker.log

# Common issues:
# - OPENAI_API_KEY not set → Check .env
# - SUPABASE_SERVICE_ROLE_KEY not set → Check .env
# - Storage bucket doesn't exist → Create "letters" bucket in Supabase
```

### Issue: "No module named 'docx'"
```bash
pip install python-docx
```

---

## Next: Deploy to Railway

Once local testing works, deploy the worker to Railway:

1. Create new Railway project
2. Add PostgreSQL database
3. Add new service → "Empty Service"
4. Configure service:
   - **Name:** jobcopilot-worker
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `cd backend && python -m app.workers`
5. Add environment variables:
   - `DATABASE_URL` (from Railway PostgreSQL)
   - `SUPABASE_URL`
   - `SUPABASE_SERVICE_ROLE_KEY`
   - `OPENAI_API_KEY`
   - `STORAGE_BUCKET=letters`

---

## Files Created for You

```
backend/
├── TESTING_NOW.md              ← You are here!
├── QUICK_START_B5.md           ← Quick reference
├── scripts/
│   ├── start_all.sh            ← Start backend + worker
│   ├── stop_all.sh             ← Stop all services
│   ├── get_jwt_token.sh        ← Get Supabase JWT token
│   └── test_b5.sh              ← Run automated tests
└── logs/
    ├── backend.log             ← Backend API logs
    └── worker.log              ← Worker logs

../B5_MANUAL_TESTING.md         ← Comprehensive testing guide
```

---

**Ready to test? Start with Step 1! 🎉**
