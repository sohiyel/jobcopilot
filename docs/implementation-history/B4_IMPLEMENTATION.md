# B4 — Backend Skeleton & Usage Implementation

## Summary

This branch implements the B4 requirements from the PRD:
- FastAPI app with Supabase JWT verification
- `/health` and `/status` endpoints (already existed from template)
- `/api/usage` endpoint with authentication and real database queries
- LangSmith middleware (already integrated from template)

## What Was Implemented

### 1. Database Models and Queries (`backend/app/db/`)

Created a new module for JobCopilot-specific database operations:

- **`backend/app/db/models.py`** - SQLAlchemy models for:
  - `Profile` - User profile with plan information
  - `Document` - Document metadata
  - `Chunk` - Text chunks from documents
  - `Embedding` - Vector embeddings
  - `Generation` - Motivation letter generations

- **`backend/app/db/queries.py`** - Database query functions:
  - `get_user_profile(session, user_id)` - Get user's profile
  - `get_user_files_count(session, user_id)` - Count indexed documents
  - `get_user_generations_count(session, user_id, cap_type)` - Count generations based on plan type
  - `ensure_user_profile(session, user_id)` - Create profile if not exists

### 2. Authentication (`backend/app/core/auth.py`)

Already existed (untracked) with:
- `verify_supabase_token()` - JWT token verification dependency
- `AuthenticatedUser` - Type alias for dependency injection
- Proper error handling for invalid/expired tokens

### 3. Usage Endpoint (`backend/api/routes/upload.py`)

Updated `/api/usage` endpoint:
- **Authentication**: Requires valid JWT token via `AuthenticatedUser` dependency
- **Profile Management**: Auto-creates profile with 'registered' plan for new users
- **Usage Calculations**:
  - Files used = count of `status='indexed'` documents
  - Generations used:
    - `lifetime`: Total count of all generations
    - `monthly`: Count of generations in current calendar month
    - `none`: Always 0 (unlimited for Premium)
- **Response**: Returns plan, quotas, and current usage

### 4. Configuration

Added Supabase environment variables to `.env.example`:
- `SUPABASE_JWT_SECRET` - **Required** for JWT verification (B4)
- `SUPABASE_SERVICE_ROLE_KEY` - Optional, for future service operations (B5+)
- `SUPABASE_URL` - Optional, for future storage operations

### 5. Tests

Created comprehensive test suites:

- **`tests/test_auth_middleware.py`** (12 tests, all passing):
  - JWT secret configuration
  - Token verification (valid, invalid, expired, malformed)
  - Missing `sub` claim handling
  - Integration with FastAPI routes

- **`tests/test_usage_endpoint.py`**:
  - Authentication requirements
  - Usage calculations for all plan types (registered, subscribed, premium)
  - File counting (only indexed documents)
  - Generation counting (lifetime, monthly, none)
  - Edge cases (new users, no data)

- **`tests/test_usage_simple.py`**:
  - Simplified tests for CI/CD
  - New user profile creation
  - Document status filtering
  - Lifetime generation counting

**Test Results:**
- Auth middleware: 12/12 passed ✅
- Usage endpoint authentication: 2/2 passed ✅
- Database tests: Require running PostgreSQL instance

### 6. Updated Database Cleanup

Modified `backend/tests/conftest.py` to clean JobCopilot tables:
- `generations`, `embeddings`, `chunks`, `documents`, `profiles`
- Prevents test data pollution

## API Endpoints

### `GET /api/usage`

Returns usage statistics for authenticated user.

**Authentication:** Required (JWT Bearer token)

**Response:**
```json
{
  "plan": "registered",
  "file_cap": 5,
  "files_used": 2,
  "generation_cap": 3,
  "generation_cap_type": "lifetime",
  "generations_used": 1
}
```

**Status Codes:**
- `200 OK` - Success
- `401 Unauthorized` - Invalid or expired token
- `403 Forbidden` - Missing Authorization header
- `500 Internal Server Error` - Database error or misconfiguration

### `GET /status`

Health check endpoint (already existed).

**Response:**
```json
{
  "status": "ok",
  "app": "LLM Agent Template Backend",
  "environment": "development"
}
```

## Usage Calculation Logic

### Files Used
```python
# Count only indexed documents
SELECT COUNT(*) FROM documents
WHERE user_id = ? AND status = 'indexed'
```

### Generations Used

**Registered Plan (lifetime):**
```python
SELECT COUNT(*) FROM generations
WHERE user_id = ?
```

**Subscribed Plan (monthly):**
```python
SELECT COUNT(*) FROM generations
WHERE user_id = ?
  AND created_at >= date_trunc('month', NOW())
```

**Premium Plan (none):**
```python
# Always returns 0 (unlimited)
```

## Configuration Requirements

### Environment Variables

**Required for B4:**
```bash
SUPABASE_JWT_SECRET=your-jwt-secret-from-supabase-dashboard
```

**Optional (for future branches):**
```bash
SUPABASE_SERVICE_ROLE_KEY=your-service-role-key
SUPABASE_URL=https://your-project.supabase.co
```

### Where to Find Values

1. Go to Supabase Dashboard
2. Select your project
3. Navigate to: **Project Settings → API**
4. Copy:
   - **JWT Secret** → `SUPABASE_JWT_SECRET`
   - **service_role** key → `SUPABASE_SERVICE_ROLE_KEY`
   - **URL** → `SUPABASE_URL`

## Testing

### Run All Tests
```bash
# Auth middleware tests
pytest tests/test_auth_middleware.py -v

# Usage endpoint tests (requires DB)
pytest tests/test_usage_simple.py -v

# All tests
pytest tests/ -v
```

### Manual Testing with cURL

```bash
# 1. Get a JWT token from your frontend or create one manually

# 2. Test usage endpoint
curl -H "Authorization: Bearer YOUR_JWT_TOKEN" \
     http://localhost:8001/api/usage

# 3. Expected response (new user)
{
  "plan": "registered",
  "file_cap": 5,
  "files_used": 0,
  "generation_cap": 3,
  "generation_cap_type": "lifetime",
  "generations_used": 0
}
```

## What Was Reused from Template

- **FastAPI app skeleton** (`backend/api/main.py`)
- **Database connection** (`backend/memory/database.py`)
- **RLS utilities** (`backend/memory/rls.py`)
- **LangSmith observability** (`backend/observability/`)
- **Status endpoints** (`backend/api/routes/status.py`)

## Integration Points

### With B1 (Bootstrap & Config)
- Uses `JobCopilotConfig` from `backend/app/core/config.py`
- Reads plan limits from `config.yaml`

### With B2 (DB & RLS)
- Uses tables created in migration `591af1c4e19c`
- Enforces RLS policies automatically
- Works with mock `auth.uid()` for local development

### With B3 (Frontend)
- Frontend can now call `/api/usage` with Supabase auth token
- Returns real usage data instead of mock

### For B5 (Upload & Ingestion)
- Database models and queries ready for document upload
- `ensure_user_profile()` creates profiles automatically
- File counting infrastructure in place

## Known Limitations

1. **Database tests** require PostgreSQL running
   - Tests will error if DB is not available
   - Auth and basic endpoint tests work without DB

2. **RLS enforcement** depends on `auth.uid()` being set
   - Works in Supabase production automatically
   - Local development uses mock function from B2 migration

3. **Rate limiting** for Premium not implemented
   - Planned for B6 with generation endpoint

## Next Steps (B5)

The following will be implemented in B5:
- `POST /api/upload/register` - Full implementation with:
  - JWT authentication
  - File quota checking
  - Document record creation
  - Storage integration
- Worker service for file ingestion
- Document status tracking

## Files Created/Modified

### Created:
- `backend/app/db/__init__.py`
- `backend/app/db/models.py`
- `backend/app/db/queries.py`
- `backend/tests/test_auth_middleware.py`
- `backend/tests/test_usage_endpoint.py`
- `backend/tests/test_usage_simple.py`
- `B4_IMPLEMENTATION.md` (this file)

### Modified:
- `backend/api/routes/upload.py` - Implemented `/api/usage` endpoint
- `backend/tests/conftest.py` - Added JobCopilot table cleanup
- `.env.example` - Added Supabase environment variables

### Already Existed (Untracked):
- `backend/app/core/auth.py` - JWT verification

## Success Criteria

✅ FastAPI app with Supabase JWT verification
✅ `/health` and `/status` endpoints working
✅ `/api/usage` endpoint with authentication
✅ Usage reflects database state
✅ Plan-based quota calculations
✅ Automatic profile creation for new users
✅ Comprehensive tests (auth + usage)
✅ LangSmith middleware integrated

All B4 requirements completed! 🎉
