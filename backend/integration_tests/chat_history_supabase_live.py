"""Opt-in live Supabase integration checks for Phase 6 chat history.

Run from the repository root with access tokens, or email/password credentials,
for two existing disposable users in the project named by backend/.env. Tokens
take precedence when both methods are configured. This script does not call
Gemini or access health records.
"""

from __future__ import annotations

import os
import re
import sys
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from dotenv import load_dotenv
from fastapi import HTTPException

from backend.routes.assistant import _require_owned_session
from backend.services.chat_history_service import ChatHistoryService
from backend.supabase_client import get_supabase_client, get_user_scoped_supabase_client

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ENV_FILE = REPOSITORY_ROOT / "backend" / ".env"
# Keep explicitly supplied process variables authoritative; populate only
# values that are absent from the process environment.
load_dotenv(dotenv_path=BACKEND_ENV_FILE, override=False)

_SENSITIVE_NAME = re.compile(r"(?:TOKEN|KEY|PASSWORD|PASSWD|SECRET|CREDENTIAL)", re.IGNORECASE)
_LABELLED_SECRET = re.compile(
    r"\b(api[_-]?key|access[_-]?token|refresh[_-]?token|password|passwd|client[_-]?secret)"
    r"(\s*[:=]\s*)([^\s,;]+)",
    re.IGNORECASE,
)
_BEARER_SECRET = re.compile(r"\bBearer\s+[^\s,;]+", re.IGNORECASE)
_JWT_SECRET = re.compile(r"\b[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}\b")
_COMMON_API_KEY = re.compile(
    r"\b(?:AIza[0-9A-Za-z_-]{16,}|sk-[A-Za-z0-9_-]{16,}|"
    r"gh[pousr]_[A-Za-z0-9_]{16,}|sb_(?:secret|publishable)_[A-Za-z0-9_-]{16,})\b"
)


def _configured_secret_values() -> list[str]:
    """Collect local credential values for exact-match redaction, never output them."""
    secrets = [
        value.strip().strip("\"'")
        for name, value in os.environ.items()
        if _SENSITIVE_NAME.search(name) and value.strip()
    ]
    if BACKEND_ENV_FILE.is_file():
        for line in BACKEND_ENV_FILE.read_text(encoding="utf-8").splitlines():
            match = re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$", line)
            if match and _SENSITIVE_NAME.search(match.group(1)):
                value = match.group(2).strip().strip("\"'")
                if value:
                    secrets.append(value)
    return sorted(set(secrets), key=len, reverse=True)


def _safe_traceback(exc: Exception) -> str:
    """Format useful diagnostics while redacting configured and recognizable secrets."""
    formatted = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    for secret in _configured_secret_values():
        formatted = formatted.replace(secret, "[REDACTED]")
    formatted = _LABELLED_SECRET.sub(r"\1\2[REDACTED]", formatted)
    formatted = _BEARER_SECRET.sub("Bearer [REDACTED]", formatted)
    formatted = _JWT_SECRET.sub("[REDACTED_TOKEN]", formatted)
    return _COMMON_API_KEY.sub("[REDACTED_KEY]", formatted)


def _access_token_for_user(user_label: str) -> str:
    token_name = f"TEST_USER_{user_label}_ACCESS_TOKEN"
    token = os.environ.get(token_name, "").strip()
    if token:
        return token

    email_name = f"TEST_USER_{user_label}_EMAIL"
    password_name = f"TEST_USER_{user_label}_PASSWORD"
    email = os.environ.get(email_name, "").strip()
    password = os.environ.get(password_name, "")
    if not email or not password:
        raise RuntimeError(
            f"Set {token_name}, or set both {email_name} and {password_name}"
        )

    try:
        # get_supabase_client uses the configured SUPABASE_URL and anon key.
        # It authenticates this existing disposable user; it never signs up users.
        auth_response = get_supabase_client().auth.sign_in_with_password(
            {"email": email, "password": password}
        )
    except Exception:
        raise RuntimeError(
            f"Supabase Auth sign-in failed for test user {user_label}; "
            "check the credentials, account status, and project configuration"
        ) from None

    session = getattr(auth_response, "session", None)
    access_token = getattr(session, "access_token", None)
    if not isinstance(access_token, str) or not access_token.strip():
        raise RuntimeError(
            f"Supabase Auth returned no access token for test user {user_label}"
        )
    return access_token.strip()


def _user_id_for_token(token: str) -> str:
    # Auth verification uses the existing public-key client; all table/RPC
    # operations below use a per-user JWT-scoped client.
    response = get_supabase_client().auth.get_user(token)
    user = response.user if response is not None else None
    if user is None or not getattr(user, "id", None):
        raise RuntimeError("A configured test access token is invalid or expired")
    return str(user.id)


def _parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _expect_not_found(action: Any, description: str) -> None:
    try:
        action()
    except HTTPException as exc:
        if exc.status_code == 404:
            return
        raise AssertionError(f"{description} returned HTTP {exc.status_code}") from None
    raise AssertionError(f"{description} unexpectedly succeeded")


def run_live_checks() -> None:
    token_a = _access_token_for_user("A")
    token_b = _access_token_for_user("B")
    if token_a == token_b:
        raise RuntimeError("The two test access tokens must belong to different users")

    user_a_id = _user_id_for_token(token_a)
    user_b_id = _user_id_for_token(token_b)
    if user_a_id == user_b_id:
        raise RuntimeError("The two test access tokens must belong to different users")

    # These clients attach the supplied end-user JWT; no service-role client/key
    # is used for table or RPC operations.
    supabase_a = get_user_scoped_supabase_client(token_a)
    supabase_b = get_user_scoped_supabase_client(token_b)

    session_id: UUID | None = None
    try:
        session = ChatHistoryService.create_session(supabase_a, user_a_id)
        session_id = UUID(str(session["id"]))
        assert str(session["user_id"]) == user_a_id
        print("PASS: User A created an owned session")

        ChatHistoryService.persist_turn(
            supabase_a,
            session_id,
            "Synthetic integration question: what was my sample value?",
            "Synthetic integration response: no health data was queried.",
            [],
        )
        own_history = ChatHistoryService.get_session_history(
            supabase_a, user_a_id, session_id, limit=10, offset=0
        )
        assert str(own_history["session"]["id"]) == str(session_id)
        assert [message["role"] for message in own_history["messages"]] == ["user", "assistant"]
        assert own_history["messages"][0]["content"].startswith("Synthetic integration question:")
        assert own_history["messages"][1]["content"].startswith("Synthetic integration response:")
        assert own_history["messages"][1]["sources"] == []
        first_updated_at = own_history["session"]["updated_at"]
        print("PASS: User A persisted and retrieved a synthetic message pair")

        ChatHistoryService.persist_turn(
            supabase_a,
            session_id,
            "Synthetic follow-up question for timestamp check.",
            "Synthetic follow-up response for timestamp check.",
            [],
        )
        updated_session = ChatHistoryService.get_owned_session(
            supabase_a, user_a_id, session_id
        )
        assert _parse_timestamp(updated_session["updated_at"]) > _parse_timestamp(first_updated_at)
        print("PASS: updated_at advanced after a subsequent pair")

        _expect_not_found(
            lambda: ChatHistoryService.get_session_history(
                supabase_b, user_b_id, session_id, limit=10, offset=0
            ),
            "User B session read",
        )
        _expect_not_found(
            lambda: _require_owned_session(supabase_b, user_b_id, session_id),
            "User B continuation ownership check",
        )
        _expect_not_found(
            lambda: ChatHistoryService.delete_session(supabase_b, user_b_id, session_id),
            "User B session deletion",
        )
        assert ChatHistoryService.get_owned_session(supabase_a, user_a_id, session_id)
        print("PASS: User B could not read, pass the continuation ownership check, or delete User A's session")

        ChatHistoryService.delete_session(supabase_a, user_a_id, session_id)
        cascade_response = (
            supabase_a.table("chat_messages")
            .select("id")
            .eq("session_id", str(session_id))
            .execute()
        )
        assert not (cascade_response.data or []), "Messages remained after deleting the parent session"
        print("PASS: User A deleted the session and its messages were removed by cascade")
    finally:
        # This ID is set only after this script creates its disposable session.
        # Never enumerate or delete any other sessions or messages.
        if session_id is not None:
            ChatHistoryService.delete_session(
                supabase_a, user_a_id, session_id, missing_ok=True
            )


def main() -> int:
    try:
        run_live_checks()
    except Exception as exc:
        # Tracebacks omit locals; sanitize exception messages and configured
        # credentials before displaying details to help diagnose setup failures.
        print("FAIL: live chat-history integration check", file=sys.stderr)
        print(_safe_traceback(exc), file=sys.stderr, end="")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
