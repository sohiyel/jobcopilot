# Fix: RLS Policy Error

## Problem

You're getting: **"new row violates row-level security policy"**

### Root Cause

The old RLS migration (198559d00222) created policies for the template tables that checked for an `owner` column. When the B4 migration renamed these tables to `template_documents` and `template_chunks`, and created NEW tables called `documents` and `chunks` with `user_id` instead of `owner`, the old policies still existed and conflicted with the new structure.

## Solution

I've created a new migration (`df198be220c5_fix_drop_old_rls_policies.py`) that drops the conflicting old policies.

### Steps to Fix

1. **Start your database** (if not running):
   ```bash
   make up  # or docker-compose up -d
   ```

2. **Run the migration**:
   ```bash
   make migrate
   ```

   This will apply the new migration that drops the conflicting policies.

3. **Test the fix**:
   ```bash
   # Try your upload operation again
   curl -X POST http://localhost:8002/api/upload/register \
     -H "Authorization: Bearer $TOKEN" \
     -H "Content-Type: application/json" \
     -d '{
       "file_name": "test.pdf",
       "storage_path": "USER_ID/test.pdf",
       "mime": "application/pdf",
       "size_bytes": 1024
     }'
   ```

## What the Migration Does

The migration (`backend/alembic/versions/df198be220c5_fix_drop_old_rls_policies.py`) drops the old conflicting policies:

```sql
-- Drop old policies from template_documents
DROP POLICY IF EXISTS documents_isolation_policy ON template_documents;
DROP POLICY IF EXISTS documents_admin_policy ON template_documents;

-- Drop old policies from template_chunks
DROP POLICY IF EXISTS chunks_isolation_policy ON template_chunks;
DROP POLICY IF EXISTS chunks_admin_policy ON template_chunks;
```

The **NEW** policies on the `documents` and `chunks` tables (created in B4 migration) are correct and use `user_id` with `auth.uid()`.

## Alternative: Manual Fix

If you can't run migrations, you can manually execute in your database:

```sql
-- Connect to your database
psql your_database_url

-- Drop the conflicting policies
DROP POLICY IF EXISTS documents_isolation_policy ON template_documents;
DROP POLICY IF EXISTS documents_admin_policy ON template_documents;
DROP POLICY IF EXISTS chunks_isolation_policy ON template_chunks;
DROP POLICY IF EXISTS chunks_admin_policy ON template_chunks;
```

## Verification

After applying the fix, verify:

1. **Check policies on new documents table**:
   ```sql
   \d+ documents
   ```

   Should show policies:
   - `documents_isolation_policy` (using user_id = auth.uid())
   - `documents_service_role_policy` (for backend operations)

2. **Try inserting a test document**:
   ```sql
   -- Set user context (simulates authenticated user)
   SET LOCAL app.current_user_id = 'some-uuid-here';

   -- Try insert
   INSERT INTO documents (user_id, file_name, storage_path, mime, size_bytes, sha256)
   VALUES ('some-uuid-here', 'test.pdf', 'path/test.pdf', 'application/pdf', 1024, 'hash');
   ```

   Should succeed without RLS violations.

## Background

**Old Migration (198559d00222)** - Created template table policies:
- Used `owner` field
- Applied to original `documents` and `chunks` tables

**B4 Migration (591af1c4e19c)** - JobCopilot tables:
- Renamed old tables to `template_documents`, `template_chunks`
- Created NEW `documents`, `chunks` tables with `user_id`
- Created NEW policies using `auth.uid()`

**Issue**: Old policies still referenced `owner` column that doesn't exist in new tables, causing RLS violations.

**Fix Migration (df198be220c5)** - This fix:
- Drops old policies from template tables
- Leaves new policies on JobCopilot tables intact

---

**After running the migration, the RLS error should be resolved!**
