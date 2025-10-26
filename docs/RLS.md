# Row-Level Security (RLS) for Multi-Tenancy

This guide explains how to enable and use PostgreSQL Row-Level Security (RLS) for multi-tenant deployments of the LLM Agent Template.

## Overview

Row-Level Security (RLS) provides database-level enforcement of data isolation between users/tenants. When enabled, users can only access data that belongs to them, even if the application code has bugs or is compromised.

### Benefits

- **Defense in depth**: Database-level enforcement prevents data leakage even if application logic fails
- **Compliance**: Helps meet regulatory requirements (GDPR, HIPAA, SOC 2)
- **Simplified code**: Less application-level authorization logic required
- **Audit trail**: PostgreSQL logs all policy violations

### Architecture

```
┌─────────────────────────────────────────────────────────┐
│                  Application Layer                       │
│  ┌──────────────────────────────────────────────────┐   │
│  │  API Request (with user_id from auth token)      │   │
│  └──────────────────────────────────────────────────┘   │
│                         │                                │
│                         ▼                                │
│  ┌──────────────────────────────────────────────────┐   │
│  │  rls_context(session, user_id="user123")         │   │
│  │  Sets: app.current_user_id = 'user123'           │   │
│  └──────────────────────────────────────────────────┘   │
│                         │                                │
└─────────────────────────┼────────────────────────────────┘
                          ▼
┌─────────────────────────────────────────────────────────┐
│              PostgreSQL Database Layer                   │
│  ┌──────────────────────────────────────────────────┐   │
│  │  RLS Policies (USING clauses)                    │   │
│  │  - sessions: user_id = current_setting(...)      │   │
│  │  - messages: via session_id FK                   │   │
│  │  - documents: owner = current_setting(...)       │   │
│  │  - chunks: via document_id FK                    │   │
│  └──────────────────────────────────────────────────┘   │
│                         │                                │
│                         ▼                                │
│  ┌──────────────────────────────────────────────────┐   │
│  │  Query Results (filtered by user_id)             │   │
│  │  Only returns rows matching current user         │   │
│  └──────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────┘
```

## Setup

### 1. Run the RLS Migration

Apply the database migration to enable RLS policies:

```bash
cd backend
alembic upgrade head
```

This migration:
- Enables RLS on `sessions`, `messages`, `documents`, and `chunks` tables
- Creates isolation policies for each table (users can only access their own data)
- Creates admin policies (operations without user context bypass RLS)

### 2. Enable RLS in Configuration

Update your `.env` file:

```bash
# Enable RLS enforcement
SECURITY_RLS_ENABLED=true

# Optional: Require user_id for all operations (no admin bypass)
SECURITY_RLS_STRICT_MODE=false
```

### 3. Update Application Code

Use RLS-aware methods in your application:

```python
from backend.persistence.store import MemoryStore
from backend.config.settings import get_settings

store = MemoryStore()
settings = get_settings()

# Extract user_id from authentication (e.g., JWT token)
user_id = "user123"  # From your auth system

if settings.security_rls_enabled:
    # Use RLS-aware methods
    session = await store.get_or_create_session_rls(
        session_id="session456",
        user_id=user_id
    )

    messages = await store.get_messages_rls(
        session_id="session456",
        user_id=user_id
    )

    await store.add_message_rls(
        session_id="session456",
        user_id=user_id,
        role="user",
        content="Hello!"
    )
else:
    # Use standard methods (single-tenant mode)
    session = await store.get_or_create_session(
        session_id="session456",
        user_id=user_id
    )
```

## RLS Policies

### Sessions Table

```sql
-- Users can only access their own sessions
CREATE POLICY sessions_isolation_policy ON sessions
FOR ALL
USING (user_id = current_setting('app.current_user_id', TRUE)::TEXT);

-- Admin bypass (when no user context is set)
CREATE POLICY sessions_admin_policy ON sessions
FOR ALL
USING (current_setting('app.current_user_id', TRUE) IS NULL OR
       current_setting('app.current_user_id', TRUE) = '');
```

### Messages Table

```sql
-- Users can only access messages from their sessions
CREATE POLICY messages_isolation_policy ON messages
FOR ALL
USING (
    session_id IN (
        SELECT id FROM sessions
        WHERE user_id = current_setting('app.current_user_id', TRUE)::TEXT
    )
);
```

### Documents Table

```sql
-- Users can only access their own documents
CREATE POLICY documents_isolation_policy ON documents
FOR ALL
USING (owner = current_setting('app.current_user_id', TRUE)::TEXT);
```

### Chunks Table

```sql
-- Users can only access chunks from their documents
CREATE POLICY chunks_isolation_policy ON chunks
FOR ALL
USING (
    document_id IN (
        SELECT id FROM documents
        WHERE owner = current_setting('app.current_user_id', TRUE)::TEXT
    )
);
```

## Usage Patterns

### Pattern 1: Context Manager (Recommended)

Use the `rls_context()` context manager for automatic setup and teardown:

```python
from backend.persistence.database import get_session
from backend.persistence.rls import rls_context
from sqlalchemy import select
from backend.persistence.models import Session

async with get_session() as db:
    async with rls_context(db, user_id="user123"):
        # All queries within this context are filtered by user_id
        result = await db.execute(select(Session))
        sessions = result.scalars().all()
        # Only returns sessions where user_id = 'user123'
```

### Pattern 2: Manual Context Setting

For more control, use `set_rls_user()` and `reset_rls_user()`:

```python
from backend.persistence.database import get_session
from backend.persistence.rls import set_rls_user, reset_rls_user

async with get_session() as db:
    try:
        await set_rls_user(db, "user123")
        # Perform operations
        result = await db.execute(select(Session))
    finally:
        await reset_rls_user(db)
```

### Pattern 3: High-Level Store Methods

Use the built-in RLS-aware store methods:

```python
from backend.persistence.store import MemoryStore

store = MemoryStore()

# These methods automatically handle RLS context
session = await store.get_or_create_session_rls(
    session_id="session456",
    user_id="user123"
)

messages = await store.get_messages_rls(
    session_id="session456",
    user_id="user123",
    limit=50
)

await store.add_message_rls(
    session_id="session456",
    user_id="user123",
    role="assistant",
    content="How can I help?"
)
```

## Authentication Integration

### JWT Token Integration

Extract `user_id` from JWT tokens:

```python
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import jwt

security = HTTPBearer()

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> str:
    """Extract user_id from JWT token."""
    try:
        token = credentials.credentials
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"]
        )
        user_id = payload.get("sub")  # Subject claim
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token: missing user_id"
            )
        return user_id
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
        )

# Use in endpoints
@app.post("/chat")
async def chat(
    request: ChatRequest,
    user_id: str = Depends(get_current_user)
):
    # Use RLS-aware methods with user_id
    store = MemoryStore()
    session = await store.get_or_create_session_rls(
        session_id=request.session_id,
        user_id=user_id
    )
    # ...
```

### Session-Based Auth

For session-based authentication:

```python
from backend.persistence.rls import extract_user_id_from_session_id

# If session_id encodes user_id (e.g., "user123_session456")
user_id = extract_user_id_from_session_id(session_id)

if not user_id:
    raise ValueError("Invalid session_id format")
```

## Admin Operations

### Bypass RLS for Admin Tasks

For migrations, admin dashboards, or background jobs:

```python
from backend.persistence.rls import rls_context

# Pass None or empty string for admin mode
async with get_session() as db:
    async with rls_context(db, user_id=None):
        # Admin has access to all data
        all_sessions = await db.execute(select(Session))
```

### Conditional RLS

Use configuration to toggle RLS:

```python
from backend.config.settings import get_settings

settings = get_settings()

if settings.security_rls_enabled:
    # Production: enforce RLS
    await store.get_messages_rls(session_id, user_id)
else:
    # Development: skip RLS
    await store.get_messages(session_id)
```

## Testing

### Unit Tests

Test RLS enforcement:

```python
import pytest
from backend.persistence.store import MemoryStore

@pytest.mark.asyncio
async def test_rls_isolates_users():
    store = MemoryStore()

    # Create sessions for two users
    await store.create_session("s1", user_id="user1")
    await store.create_session("s2", user_id="user2")

    # Add messages
    await store.add_message("s1", "user", "User1 message")
    await store.add_message("s2", "user", "User2 message")

    # Verify isolation (when RLS is enabled)
    messages_u1 = await store.get_messages_rls("s1", "user1")
    assert len(messages_u1) == 1
    assert messages_u1[0].content == "User1 message"

    # User2 cannot access user1's messages
    with pytest.raises(PermissionError):
        await store.get_messages_rls("s1", "user2")
```

### Integration Tests

Test end-to-end with authentication:

```bash
# User 1 creates a session
curl -X POST http://localhost:8001/chat \
  -H "Authorization: Bearer <user1_token>" \
  -d '{"session_id": "s1", "message": "Hello"}'

# User 2 cannot access user 1's session
curl -X POST http://localhost:8001/chat \
  -H "Authorization: Bearer <user2_token>" \
  -d '{"session_id": "s1", "message": "Trying to access"}' \
  # Should return 403 Forbidden
```

## Performance Considerations

### Indexing

Ensure proper indexes exist on user_id columns:

```sql
-- Already created in models, but verify:
CREATE INDEX IF NOT EXISTS ix_sessions_user_id ON sessions(user_id);
CREATE INDEX IF NOT EXISTS ix_documents_owner ON documents(owner);
```

### Policy Performance

RLS policies use subqueries which can impact performance. Monitor with:

```sql
EXPLAIN ANALYZE
SELECT * FROM messages WHERE session_id = 'test';
```

### Optimization Tips

1. **Use connection pooling** to reuse database connections
2. **Set RLS context once per request** rather than per query
3. **Cache user permissions** in application layer for frequently accessed data
4. **Monitor slow queries** and add indexes as needed

## Security Best Practices

### 1. Always Validate user_id

```python
def validate_user_id(user_id: str) -> bool:
    """Validate user_id format to prevent injection."""
    if not user_id or len(user_id) > 255:
        return False
    # Additional validation as needed
    return True
```

### 2. Use Parameterized Queries

Never concatenate user input directly into SQL:

```python
# BAD - SQL injection risk
await session.execute(f"SET LOCAL app.current_user_id = '{user_id}';")

# GOOD - Use parameterized queries (handled by rls.py)
from backend.persistence.rls import set_rls_user
await set_rls_user(session, user_id)
```

### 3. Audit RLS Policy Changes

Log all policy changes:

```sql
-- Enable audit logging
ALTER TABLE sessions ENABLE ROW LEVEL SECURITY;

-- Monitor policy changes
SELECT * FROM pg_policies WHERE tablename IN ('sessions', 'messages', 'documents', 'chunks');
```

### 4. Test Policy Enforcement

Regularly test that policies prevent unauthorized access:

```python
async def test_unauthorized_access():
    """Verify user cannot access other users' data."""
    # Attempt to access another user's session
    with pytest.raises(PermissionError):
        await store.get_messages_rls("other_user_session", "attacker_user_id")
```

## Troubleshooting

### Issue: "Infinite recursion detected in policy"

**Cause**: Policy subquery references the same table with RLS enabled.

**Solution**: Use non-recursive policies or disable RLS on intermediate queries.

### Issue: "Permission denied for table"

**Cause**: Database user lacks permissions.

**Solution**: Grant necessary permissions:

```sql
GRANT SELECT, INSERT, UPDATE, DELETE ON sessions TO your_app_user;
```

### Issue: "RLS context not set"

**Cause**: `app.current_user_id` is not set in the session.

**Solution**: Ensure `rls_context()` or `set_rls_user()` is called:

```python
async with rls_context(db, user_id):
    # Your queries here
```

### Issue: Admin operations failing

**Cause**: Admin policy not allowing NULL user context.

**Solution**: Use `rls_context(db, None)` for admin operations.

## Rolling Back RLS

If you need to completely roll back the RLS implementation:

### Option 1: Disable RLS via Configuration

Temporarily disable RLS without removing database policies:

```bash
# In .env
SECURITY_RLS_ENABLED=false
```

This keeps policies in place but stops the application from using RLS-aware methods.

### Option 2: Downgrade Migration

Completely remove RLS policies and indexes:

```bash
cd backend
alembic downgrade -1
```

This will:
- Drop all RLS policies (isolation and admin policies)
- Disable RLS on all tables
- Remove performance indexes created for RLS

**Warning**: After downgrading, your application will no longer have database-level data isolation. Ensure your application code handles authorization correctly.

### Option 3: Disable at Database Level

Disable RLS without removing policies (requires superuser):

```sql
-- Disable RLS on specific tables
ALTER TABLE sessions DISABLE ROW LEVEL SECURITY;
ALTER TABLE messages DISABLE ROW LEVEL SECURITY;
ALTER TABLE documents DISABLE ROW LEVEL SECURITY;
ALTER TABLE chunks DISABLE ROW LEVEL SECURITY;

-- Re-enable later
ALTER TABLE sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunks ENABLE ROW LEVEL SECURITY;
```

### Rollback Checklist

Before rolling back RLS:

- [ ] Backup your database
- [ ] Verify application code has proper authorization checks
- [ ] Test in staging environment first
- [ ] Update monitoring/alerting for authorization failures
- [ ] Document why RLS is being disabled
- [ ] Plan for re-enabling RLS in the future

## Disabling RLS Temporarily

To temporarily disable RLS for debugging without rolling back:

```bash
# In .env
SECURITY_RLS_ENABLED=false
```

Or use admin context in code:

```python
# Bypass RLS for admin operations
async with rls_context(db, None):
    # Queries here will bypass RLS policies
    all_sessions = await db.execute(select(Session))
```

## Migration from Single-Tenant to Multi-Tenant

### Step 1: Add user_id to existing sessions

```sql
-- Backfill user_id for existing sessions
UPDATE sessions SET user_id = 'default_user' WHERE user_id IS NULL;
```

### Step 2: Run RLS migration

```bash
alembic upgrade head
```

### Step 3: Enable RLS gradually

```bash
# Start with RLS disabled
SECURITY_RLS_ENABLED=false

# Test with RLS enabled in staging
SECURITY_RLS_ENABLED=true

# Deploy to production
SECURITY_RLS_ENABLED=true
```

## Conclusion

Row-Level Security provides robust database-level data isolation for multi-tenant deployments. By following this guide, you can:

- ✅ Enable RLS with a single migration
- ✅ Enforce user-level data isolation
- ✅ Integrate with authentication systems (JWT, sessions)
- ✅ Test isolation policies
- ✅ Monitor and debug RLS enforcement

For questions or issues, see [SECURITY.md](SECURITY.md) or open an issue on GitHub.
