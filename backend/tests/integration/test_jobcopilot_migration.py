"""Integration tests for JobCopilot B2 migration.

These tests verify that the migration applied correctly:
- All tables created
- RLS enabled
- Policies created
- Indexes created
- Constraints work

Note: These tests require a running PostgreSQL database with the migration applied.
Run with: pytest -m integration
"""

import os
import uuid

import psycopg2
import pytest

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def db_conn():
    """Create a database connection for tests."""
    # Parse DATABASE_URL from environment
    db_url = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/agent")
    # Convert asyncpg URL to psycopg2 format
    db_url = db_url.replace("postgresql+asyncpg://", "postgresql://")

    conn = psycopg2.connect(db_url)
    yield conn
    conn.close()


def test_profiles_table_exists(db_conn):
    """Test profiles table was created."""
    cur = db_conn.cursor()
    cur.execute("""
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_name = 'profiles'
        ORDER BY ordinal_position
    """)
    columns = {row[0]: row[1] for row in cur.fetchall()}

    assert "id" in columns
    assert "plan" in columns
    assert "created_at" in columns
    cur.close()


def test_documents_table_exists(db_conn):
    """Test documents table was created with correct schema."""
    cur = db_conn.cursor()
    cur.execute("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_name = 'documents'
    """)
    columns = [row[0] for row in cur.fetchall()]

    required = [
        "id",
        "user_id",
        "file_name",
        "storage_path",
        "mime",
        "size_bytes",
        "sha256",
        "status",
        "created_at",
    ]
    for col in required:
        assert col in columns, f"Missing column: {col}"
    cur.close()


def test_chunks_table_exists(db_conn):
    """Test chunks table was created."""
    cur = db_conn.cursor()
    cur.execute("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_name = 'chunks'
    """)
    columns = [row[0] for row in cur.fetchall()]

    required = ["id", "document_id", "user_id", "chunk_index", "text", "created_at"]
    for col in required:
        assert col in columns, f"Missing column: {col}"
    cur.close()


def test_embeddings_table_exists(db_conn):
    """Test embeddings table was created."""
    cur = db_conn.cursor()
    cur.execute("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_name = 'embeddings'
    """)
    columns = [row[0] for row in cur.fetchall()]

    required = ["id", "chunk_id", "user_id", "embedding", "created_at"]
    for col in required:
        assert col in columns, f"Missing column: {col}"
    cur.close()


def test_generations_table_exists(db_conn):
    """Test generations table was created."""
    cur = db_conn.cursor()
    cur.execute("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_name = 'generations'
    """)
    columns = [row[0] for row in cur.fetchall()]

    required = [
        "id",
        "user_id",
        "job_title",
        "job_description",
        "model",
        "prompt_tokens",
        "completion_tokens",
        "output_text",
        "pdf_storage_path",
        "created_at",
    ]
    for col in required:
        assert col in columns, f"Missing column: {col}"
    cur.close()


def test_rls_enabled(db_conn):
    """Test RLS is enabled on all JobCopilot tables."""
    cur = db_conn.cursor()
    cur.execute("""
        SELECT tablename, rowsecurity
        FROM pg_tables
        WHERE tablename IN ('profiles', 'documents', 'chunks', 'embeddings', 'generations')
        ORDER BY tablename
    """)
    tables = cur.fetchall()

    assert len(tables) == 5, f"Expected 5 tables, found {len(tables)}"
    for table_name, rls_enabled in tables:
        assert rls_enabled is True, f"RLS not enabled on {table_name}"
    cur.close()


def test_rls_policies_exist(db_conn):
    """Test RLS policies were created."""
    cur = db_conn.cursor()
    cur.execute("""
        SELECT tablename, policyname
        FROM pg_policies
        WHERE tablename IN ('profiles', 'documents', 'chunks', 'embeddings', 'generations')
        ORDER BY tablename, policyname
    """)
    policies = cur.fetchall()

    # Should have at least 2 policies per table (isolation + service_role)
    assert len(policies) >= 10, f"Expected at least 10 policies, found {len(policies)}"

    # Check key isolation policies exist
    policy_names = [p[1] for p in policies]
    assert "profiles_isolation_policy" in policy_names
    assert "documents_isolation_policy" in policy_names
    assert "chunks_isolation_policy" in policy_names
    assert "embeddings_isolation_policy" in policy_names
    assert "generations_isolation_policy" in policy_names
    cur.close()


def test_indexes_created(db_conn):
    """Test performance indexes were created."""
    cur = db_conn.cursor()
    cur.execute("""
        SELECT indexname
        FROM pg_indexes
        WHERE tablename IN ('profiles', 'documents', 'chunks', 'embeddings', 'generations')
        ORDER BY indexname
    """)
    indexes = [row[0] for row in cur.fetchall()]

    # Check key indexes exist
    assert any("user_id" in idx for idx in indexes), "Missing user_id indexes"
    assert any(
        "document_id" in idx or "document_chunk" in idx for idx in indexes
    ), "Missing document indexes"
    assert any("chunk_id" in idx for idx in indexes), "Missing chunk_id indexes"
    assert any(
        "created_at" in idx or "user_created" in idx for idx in indexes
    ), "Missing created_at indexes"
    assert any("vector" in idx or "embedding" in idx for idx in indexes), "Missing vector index"
    cur.close()


def test_auth_schema_exists(db_conn):
    """Test auth schema was created for local development."""
    cur = db_conn.cursor()
    cur.execute("SELECT EXISTS(SELECT 1 FROM pg_namespace WHERE nspname = 'auth')")
    exists = cur.fetchone()[0]
    assert exists, "auth schema not created"
    cur.close()


def test_auth_uid_function_exists(db_conn):
    """Test auth.uid() function was created."""
    cur = db_conn.cursor()
    cur.execute("""
        SELECT EXISTS(
            SELECT 1 FROM pg_proc p
            JOIN pg_namespace n ON p.pronamespace = n.oid
            WHERE n.nspname = 'auth' AND p.proname = 'uid'
        )
    """)
    exists = cur.fetchone()[0]
    assert exists, "auth.uid() function not created"
    cur.close()


def test_plan_constraint(db_conn):
    """Test profiles.plan constraint works."""
    cur = db_conn.cursor()
    user_id = str(uuid.uuid4())

    # Valid plan should work
    cur.execute("INSERT INTO profiles (id, plan) VALUES (%s, 'registered')", (user_id,))
    db_conn.commit()

    # Invalid plan should fail
    invalid_id = str(uuid.uuid4())
    try:
        cur.execute("INSERT INTO profiles (id, plan) VALUES (%s, 'invalid_plan')", (invalid_id,))
        db_conn.commit()
        assert False, "Should have raised constraint violation"
    except psycopg2.IntegrityError:
        db_conn.rollback()  # Expected

    # Clean up
    cur.execute("DELETE FROM profiles WHERE id = %s", (user_id,))
    db_conn.commit()
    cur.close()


def test_status_constraint(db_conn):
    """Test documents.status constraint works."""
    cur = db_conn.cursor()
    doc_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())

    # Valid status should work
    cur.execute(
        """
        INSERT INTO documents (id, user_id, file_name, storage_path, mime, size_bytes, sha256, status)
        VALUES (%s, %s, 'test.pdf', '/path', 'application/pdf', 1000, 'abc123', 'uploaded')
    """,
        (doc_id, user_id),
    )
    db_conn.commit()

    # Invalid status should fail
    invalid_id = str(uuid.uuid4())
    try:
        cur.execute(
            """
            INSERT INTO documents (id, user_id, file_name, storage_path, mime, size_bytes, sha256, status)
            VALUES (%s, %s, 'test2.pdf', '/path2', 'application/pdf', 2000, 'def456', 'invalid_status')
        """,
            (invalid_id, user_id),
        )
        db_conn.commit()
        assert False, "Should have raised constraint violation"
    except psycopg2.IntegrityError:
        db_conn.rollback()  # Expected

    # Clean up
    cur.execute("DELETE FROM documents WHERE id = %s", (doc_id,))
    db_conn.commit()
    cur.close()


def test_cascade_delete(db_conn):
    """Test foreign key cascades work."""
    cur = db_conn.cursor()
    doc_id = str(uuid.uuid4())
    chunk_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())

    # Create document
    cur.execute(
        """
        INSERT INTO documents (id, user_id, file_name, storage_path, mime, size_bytes, sha256)
        VALUES (%s, %s, 'test.pdf', '/path', 'application/pdf', 1000, 'abc123')
    """,
        (doc_id, user_id),
    )

    # Create chunk
    cur.execute(
        """
        INSERT INTO chunks (id, document_id, user_id, chunk_index, text)
        VALUES (%s, %s, %s, 0, 'test chunk')
    """,
        (chunk_id, doc_id, user_id),
    )
    db_conn.commit()

    # Delete document
    cur.execute("DELETE FROM documents WHERE id = %s", (doc_id,))
    db_conn.commit()

    # Verify chunk was also deleted
    cur.execute("SELECT COUNT(*) FROM chunks WHERE id = %s", (chunk_id,))
    count = cur.fetchone()[0]
    assert count == 0, "Chunk should have been deleted by cascade"
    cur.close()


def test_template_tables_renamed(db_conn):
    """Test old template tables were renamed."""
    cur = db_conn.cursor()
    cur.execute("""
        SELECT tablename FROM pg_tables
        WHERE tablename IN ('template_documents', 'template_chunks')
    """)
    tables = [row[0] for row in cur.fetchall()]

    # Should have renamed the old tables
    assert "template_documents" in tables, "Old documents table not renamed"
    assert "template_chunks" in tables, "Old chunks table not renamed"
    cur.close()
