import re
import logging
from typing import Any
from uuid import UUID

from fastapi import HTTPException

SESSION_FIELDS = "id, user_id, created_at, updated_at"
MESSAGE_FIELDS = "id, session_id, role, content, sources, created_at"
MAX_CONTEXT_MESSAGES = 20
logger = logging.getLogger(__name__)
_LABELLED_SECRET = re.compile(
    # Require an explicit credential label and a value that has secret-like
    # structure. This avoids rewriting ordinary explanations such as
    # "password: manager" while still catching common labelled credentials.
    r"\b(api[_-]?key|access[_-]?token|refresh[_-]?token|password|passwd|client[_-]?secret)"
    r"(\s*[:=]\s*)(?=[^\s,;]{12,}(?:\s|$|[,;]))"
    r"(?=[^\s,;]*[A-Za-z])(?=[^\s,;]*\d)[^\s,;]+",
    re.IGNORECASE,
)
_BEARER_SECRET = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{16,}", re.IGNORECASE)
_JWT_SECRET = re.compile(r"\b[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}\b")
_COMMON_API_KEY = re.compile(r"\b(?:AIza[0-9A-Za-z_-]{20,}|sk-[A-Za-z0-9]{20,}|gh[pousr]_[A-Za-z0-9]{20,})\b")


def _rows(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return [data]
    return []


class ChatHistoryService:
    """Persist and read chat history using only the caller's JWT-scoped client."""

    @staticmethod
    def redact_secrets(content: str) -> str:
        """Avoid persisting recognizable credentials included in user text."""
        content = _LABELLED_SECRET.sub(r"\1\2[REDACTED]", content)
        content = _BEARER_SECRET.sub("Bearer [REDACTED]", content)
        content = _JWT_SECRET.sub("[REDACTED_TOKEN]", content)
        return _COMMON_API_KEY.sub("[REDACTED_KEY]", content)

    @staticmethod
    def create_session(supabase: Any, user_id: str) -> dict[str, Any]:
        try:
            response = (
                supabase.table("chat_sessions")
                .insert({"user_id": user_id})
                .select(SESSION_FIELDS)
                .single()
                .execute()
            )
            session = response.data
            if not isinstance(session, dict) or not session.get("id"):
                raise RuntimeError("Session insert returned no row")
            return session
        except Exception as exc:
            logger.warning("copilot_failure category=session_create status=502")
            raise HTTPException(status_code=502, detail="Unable to create chat session") from exc

    @staticmethod
    def get_owned_session(
        supabase: Any, user_id: str, session_id: UUID | str
    ) -> dict[str, Any]:
        try:
            response = (
                supabase.table("chat_sessions")
                .select(SESSION_FIELDS)
                .eq("id", str(session_id))
                .eq("user_id", user_id)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            logger.warning("copilot_failure category=session_lookup status=502")
            raise HTTPException(status_code=502, detail="Unable to retrieve chat session") from exc
        rows = _rows(response.data)
        if not rows:
            raise HTTPException(status_code=404, detail="Chat session not found")
        return rows[0]

    @staticmethod
    def list_sessions(
        supabase: Any, user_id: str, *, limit: int, offset: int
    ) -> dict[str, Any]:
        try:
            response = (
                supabase.table("chat_sessions")
                .select(SESSION_FIELDS, count="exact")
                .eq("user_id", user_id)
                .order("updated_at", desc=True)
                .order("id", desc=True)
                .range(offset, offset + limit - 1)
                .execute()
            )
            sessions = _rows(response.data)
            total = response.count if response.count is not None else len(sessions)
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Unable to list chat sessions") from exc
        return {
            "sessions": sessions,
            "count": len(sessions),
            "pagination": {
                "limit": limit,
                "offset": offset,
                "total": total,
                "has_more": offset + len(sessions) < total,
            },
        }

    @staticmethod
    def get_session_history(
        supabase: Any,
        user_id: str,
        session_id: UUID | str,
        *,
        limit: int,
        offset: int,
    ) -> dict[str, Any]:
        session = ChatHistoryService.get_owned_session(supabase, user_id, session_id)
        try:
            response = (
                supabase.table("chat_messages")
                .select(MESSAGE_FIELDS, count="exact")
                .eq("session_id", str(session_id))
                .order("created_at", desc=False)
                .order("id", desc=False)
                .range(offset, offset + limit - 1)
                .execute()
            )
            messages = _rows(response.data)
            total = response.count if response.count is not None else len(messages)
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Unable to retrieve chat messages") from exc
        return {
            "session": session,
            "messages": messages,
            "count": len(messages),
            "pagination": {
                "limit": limit,
                "offset": offset,
                "total": total,
                "has_more": offset + len(messages) < total,
            },
        }

    @staticmethod
    def get_recent_messages_for_context(
        supabase: Any, user_id: str, session_id: UUID | str
    ) -> list[dict[str, str]]:
        """Return a bounded, chronological context from a session owned by this user."""
        ChatHistoryService.get_owned_session(supabase, user_id, session_id)
        try:
            response = (
                supabase.table("chat_messages")
                .select("role, content")
                .eq("session_id", str(session_id))
                .order("created_at", desc=True)
                .order("id", desc=True)
                .limit(MAX_CONTEXT_MESSAGES)
                .execute()
            )
            messages = _rows(response.data)
        except Exception as exc:
            logger.warning("copilot_failure category=history_retrieval status=502")
            raise HTTPException(status_code=502, detail="Unable to retrieve chat context") from exc

        context = []
        for message in reversed(messages):
            role, content = message.get("role"), message.get("content")
            if role in {"user", "assistant"} and isinstance(content, str):
                context.append({"role": role, "content": content[-2000:]})
        return context

    @staticmethod
    def delete_session(
        supabase: Any,
        user_id: str,
        session_id: UUID | str,
        *,
        missing_ok: bool = False,
    ) -> bool:
        try:
            response = (
                supabase.table("chat_sessions")
                .delete()
                .eq("id", str(session_id))
                .eq("user_id", user_id)
                .select("id")
                .execute()
            )
            deleted = bool(_rows(response.data))
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Unable to delete chat session") from exc
        if not deleted and not missing_ok:
            raise HTTPException(status_code=404, detail="Chat session not found")
        return deleted

    @staticmethod
    def persist_turn(
        supabase: Any,
        session_id: UUID | str,
        question: str,
        answer: str,
        sources: list[dict[str, Any]],
    ) -> None:
        """Persist both messages via one invoker RPC/transaction."""
        try:
            supabase.rpc(
                "persist_chat_turn",
                {
                    "p_session_id": str(session_id),
                    "p_user_content": ChatHistoryService.redact_secrets(question),
                    "p_assistant_content": answer,
                    "p_sources": sources,
                },
            ).execute()
        except Exception as exc:
            if getattr(exc, "code", None) == "P0002":
                raise HTTPException(status_code=404, detail="Chat session not found") from exc
            logger.warning("copilot_failure category=history_persistence status=503")
            raise HTTPException(status_code=503, detail="Unable to save chat response") from exc
