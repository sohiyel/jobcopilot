"""Memory store for reading and writing conversation history."""

import logging
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from backend.app.core.settings import get_settings
from backend.persistence.database import get_session
from backend.persistence.models import Message, Session
from backend.persistence.rls import rls_context
from backend.persistence.tokens import count_tokens

logger = logging.getLogger(__name__)


class MemoryStore:
    """Store and retrieve conversation history."""

    # Validation constants
    MAX_CONTENT_LENGTH = 1_000_000  # 1MB
    MAX_SESSION_ID_LENGTH = 255
    VALID_ROLES = {"system", "user", "assistant", "tool"}

    def _validate_session_id(self, session_id: str) -> None:
        """Validate session ID format."""
        if not session_id or len(session_id) > self.MAX_SESSION_ID_LENGTH:
            raise ValueError(
                f"Invalid session_id: must be 1-{self.MAX_SESSION_ID_LENGTH} characters"
            )

    def _validate_role(self, role: str) -> None:
        """Validate message role."""
        if role not in self.VALID_ROLES:
            raise ValueError(f"Invalid role '{role}': must be one of {self.VALID_ROLES}")

    def _validate_content(self, content: str) -> None:
        """Validate message content."""
        if not content:
            raise ValueError("Content cannot be empty")
        if len(content) > self.MAX_CONTENT_LENGTH:
            raise ValueError(f"Content exceeds maximum length of {self.MAX_CONTENT_LENGTH} bytes")

    async def create_session(
        self, session_id: str, user_id: Optional[str] = None, settings: Optional[str] = None
    ) -> Session:
        """Create a new conversation session.

        Args:
            session_id: Unique session identifier
            user_id: Optional user identifier
            settings: Optional JSON string of session settings

        Returns:
            Created Session object

        Raises:
            ValueError: If session_id is invalid
            IntegrityError: If session already exists
        """
        self._validate_session_id(session_id)

        try:
            async with get_session() as db:
                session = Session(id=session_id, user_id=user_id, settings=settings)
                db.add(session)
                await db.commit()
                await db.refresh(session)
                logger.info("Created session: %s", session_id)
                return session
        except IntegrityError as e:
            logger.error("Failed to create session %s: %s", session_id, e)
            raise ValueError(f"Session {session_id} already exists") from e

    async def get_or_create_session(
        self, session_id: str, user_id: Optional[str] = None
    ) -> Session:
        """Get existing session or create new one atomically.

        Args:
            session_id: Session identifier
            user_id: Optional user identifier

        Returns:
            Session object

        Raises:
            ValueError: If session_id is invalid
        """
        self._validate_session_id(session_id)

        try:
            async with get_session() as db:
                # Use INSERT ... ON CONFLICT for atomic upsert
                stmt = (
                    insert(Session)
                    .values(id=session_id, user_id=user_id)
                    .on_conflict_do_update(
                        index_elements=["id"],
                        set_={"last_active": func.now()},
                    )
                    .returning(Session)
                )

                result = await db.execute(stmt)
                session = result.scalar_one()
                await db.commit()
                await db.refresh(session)

                logger.debug("Retrieved or created session: %s", session_id)
                return session
        except Exception as e:
            logger.error("Failed to get or create session %s: %s", session_id, e)
            raise

    async def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        model: Optional[str] = None,
        finish_reason: Optional[str] = None,
        token_count: Optional[int] = None,
    ) -> Message:
        """Add a message to the conversation history.

        Args:
            session_id: Session identifier
            role: Message role (system, user, assistant, tool)
            content: Message content
            model: Optional model name used
            finish_reason: Optional finish reason for assistant messages
            token_count: Optional token count override

        Returns:
            Created Message object

        Raises:
            ValueError: If inputs are invalid
            IntegrityError: If session does not exist
        """
        # Validate inputs
        self._validate_session_id(session_id)
        self._validate_role(role)
        self._validate_content(content)

        # Calculate token count if not provided
        if token_count is None:
            try:
                token_count = count_tokens(content, model or "gpt-4o-mini")
            except Exception as e:
                logger.error("Failed to count tokens, using fallback: %s", e)
                token_count = 0  # Fallback value

        try:
            async with get_session() as db:
                message = Message(
                    session_id=session_id,
                    role=role,
                    content=content,
                    token_count=token_count,
                    model=model,
                    finish_reason=finish_reason,
                )
                db.add(message)

                # Update session last_active (will trigger onupdate)
                result = await db.execute(select(Session).where(Session.id == session_id))
                session = result.scalar_one_or_none()
                if session:
                    # Touch the session to trigger onupdate
                    db.add(session)
                else:
                    logger.warning("Session %s not found when adding message", session_id)

                await db.commit()
                await db.refresh(message)

                logger.debug(
                    "Added message to session %s: role=%s, tokens=%d",
                    session_id,
                    role,
                    token_count,
                )
                return message
        except IntegrityError as e:
            logger.error("Database integrity error adding message: %s", e)
            raise ValueError(f"Invalid session_id or constraint violation: {session_id}") from e
        except Exception as e:
            logger.error("Failed to add message to session %s: %s", session_id, e)
            raise

    async def get_messages(self, session_id: str, limit: Optional[int] = None) -> list[Message]:
        """Retrieve messages for a session.

        Args:
            session_id: Session identifier
            limit: Optional limit on number of messages (most recent)

        Returns:
            List of Message objects ordered by creation time

        Raises:
            ValueError: If session_id is invalid
        """
        self._validate_session_id(session_id)

        async with get_session() as db:
            # Order by descending to get most recent first
            query = (
                select(Message)
                .where(Message.session_id == session_id)
                .order_by(Message.created_at.desc())
            )

            if limit:
                # Use SQL LIMIT for efficiency
                query = query.limit(limit)

            result = await db.execute(query)
            # Reverse to get chronological order (oldest to newest)
            messages = list(reversed(result.scalars().all()))

            logger.debug("Retrieved %d messages for session %s", len(messages), session_id)
            return messages

    async def validate_session_access(self, session_id: str, user_id: str) -> bool:
        """Validate that a user has access to a session.

        Args:
            session_id: Session identifier
            user_id: User identifier

        Returns:
            True if user has access, False otherwise
        """
        async with get_session() as db:
            result = await db.execute(
                select(Session).where(Session.id == session_id, Session.user_id == user_id)
            )
            return result.scalar_one_or_none() is not None

    async def delete_session(self, session_id: str) -> bool:
        """Delete a session and all its messages.

        Args:
            session_id: Session identifier

        Returns:
            True if session was deleted, False if not found
        """
        async with get_session() as db:
            # Delete messages first
            result = await db.execute(select(Message).where(Message.session_id == session_id))
            messages = result.scalars().all()
            for msg in messages:
                await db.delete(msg)

            # Delete session
            result = await db.execute(select(Session).where(Session.id == session_id))
            session = result.scalar_one_or_none()

            if session:
                await db.delete(session)
                await db.commit()
                logger.info("Deleted session %s with %d messages", session_id, len(messages))
                return True

            return False

    async def get_session_stats(self, session_id: str) -> dict:
        """Get statistics for a session.

        Args:
            session_id: Session identifier

        Returns:
            Dict with session stats
        """
        messages = await self.get_messages(session_id)

        total_tokens = sum(msg.token_count or 0 for msg in messages)
        message_count = len(messages)
        turn_count = sum(1 for msg in messages if msg.role == "assistant")

        return {
            "session_id": session_id,
            "message_count": message_count,
            "turn_count": turn_count,
            "total_tokens": total_tokens,
        }

    # RLS-Aware Methods (for multi-tenant deployments)

    async def get_or_create_session_rls(self, session_id: str, user_id: str) -> Session:
        """Get or create session with RLS context enforced.

        This method enforces Row-Level Security by setting the user context,
        ensuring that users can only access their own sessions.

        Args:
            session_id: Session identifier
            user_id: User identifier (required for RLS)

        Returns:
            Session object

        Raises:
            ValueError: If session_id or user_id is invalid
            PermissionError: If user doesn't have access to the session

        Note:
            Only use this method when RLS is enabled (security_rls_enabled=True).
            For non-RLS deployments, use get_or_create_session() instead.
        """
        self._validate_session_id(session_id)
        if not user_id:
            raise ValueError("user_id is required when RLS is enabled")

        settings = get_settings()
        if not settings.security_rls_enabled:
            logger.warning("RLS is not enabled, using standard method")
            return await self.get_or_create_session(session_id, user_id)

        try:
            async with get_session() as db:
                async with rls_context(db, user_id):
                    # Use INSERT ... ON CONFLICT for atomic upsert
                    # Only update last_active if the user_id matches (prevent race conditions)
                    stmt = (
                        insert(Session)
                        .values(id=session_id, user_id=user_id)
                        .on_conflict_do_update(
                            index_elements=["id"],
                            set_={"last_active": func.now()},
                            where=Session.user_id == user_id,
                        )
                        .returning(Session)
                    )

                    result = await db.execute(stmt)
                    session = result.scalar_one()
                    await db.commit()
                    await db.refresh(session)

                    logger.debug(
                        "Retrieved or created session with RLS: %s (user=%s)", session_id, user_id
                    )
                    return session
        except Exception as e:
            logger.error("Failed to get or create session with RLS %s: %s", session_id, e)
            raise

    async def get_messages_rls(
        self, session_id: str, user_id: str, limit: Optional[int] = None
    ) -> list[Message]:
        """Retrieve messages for a session with RLS context enforced.

        Args:
            session_id: Session identifier
            user_id: User identifier (required for RLS)
            limit: Optional limit on number of messages (most recent)

        Returns:
            List of Message objects ordered by creation time

        Raises:
            ValueError: If session_id or user_id is invalid
            PermissionError: If user doesn't have access to the session

        Note:
            Only use this method when RLS is enabled (security_rls_enabled=True).
        """
        self._validate_session_id(session_id)
        if not user_id:
            raise ValueError("user_id is required when RLS is enabled")

        settings = get_settings()
        if not settings.security_rls_enabled:
            logger.warning("RLS is not enabled, using standard method")
            return await self.get_messages(session_id, limit)

        try:
            async with get_session() as db:
                async with rls_context(db, user_id):
                    # Order by descending to get most recent first
                    query = (
                        select(Message)
                        .where(Message.session_id == session_id)
                        .order_by(Message.created_at.desc())
                    )

                    if limit:
                        query = query.limit(limit)

                    result = await db.execute(query)
                    # Reverse to get chronological order (oldest to newest)
                    messages = list(reversed(result.scalars().all()))

                    logger.debug(
                        "Retrieved %d messages for session %s with RLS (user=%s)",
                        len(messages),
                        session_id,
                        user_id,
                    )
                    return messages
        except Exception as e:
            logger.error("Failed to get messages with RLS %s: %s", session_id, e)
            raise

    async def add_message_rls(
        self,
        session_id: str,
        user_id: str,
        role: str,
        content: str,
        model: Optional[str] = None,
        finish_reason: Optional[str] = None,
        token_count: Optional[int] = None,
    ) -> Message:
        """Add a message to conversation history with RLS context enforced.

        Args:
            session_id: Session identifier
            user_id: User identifier (required for RLS)
            role: Message role (system, user, assistant, tool)
            content: Message content
            model: Optional model name used
            finish_reason: Optional finish reason for assistant messages
            token_count: Optional token count override

        Returns:
            Created Message object

        Raises:
            ValueError: If inputs are invalid
            PermissionError: If user doesn't have access to the session

        Note:
            Only use this method when RLS is enabled (security_rls_enabled=True).
        """
        self._validate_session_id(session_id)
        self._validate_role(role)
        self._validate_content(content)
        if not user_id:
            raise ValueError("user_id is required when RLS is enabled")

        settings = get_settings()
        if not settings.security_rls_enabled:
            logger.warning("RLS is not enabled, using standard method")
            return await self.add_message(
                session_id, role, content, model, finish_reason, token_count
            )

        # Calculate token count if not provided
        if token_count is None:
            try:
                token_count = count_tokens(content, model or "gpt-4o-mini")
            except Exception as e:
                logger.error("Failed to count tokens, using fallback: %s", e)
                token_count = 0

        try:
            async with get_session() as db:
                async with rls_context(db, user_id):
                    message = Message(
                        session_id=session_id,
                        role=role,
                        content=content,
                        token_count=token_count,
                        model=model,
                        finish_reason=finish_reason,
                    )
                    db.add(message)

                    # Update session last_active
                    result = await db.execute(select(Session).where(Session.id == session_id))
                    session = result.scalar_one_or_none()
                    if session:
                        db.add(session)
                    else:
                        logger.warning("Session %s not found when adding message (RLS)", session_id)

                    await db.commit()
                    await db.refresh(message)

                    logger.debug(
                        "Added message to session %s with RLS: role=%s, tokens=%d (user=%s)",
                        session_id,
                        role,
                        token_count,
                        user_id,
                    )
                    return message
        except IntegrityError as e:
            logger.error("Database integrity error adding message with RLS: %s", e)
            raise ValueError(f"Invalid session_id or constraint violation: {session_id}") from e
        except Exception as e:
            logger.error("Failed to add message to session %s with RLS: %s", session_id, e)
            raise
