from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, Field, field_validator

from backend.dependencies.auth import get_authenticated_user, get_current_user_supabase_client
from backend.services.chat_history_service import ChatHistoryService
from backend.services.copilot_service import CopilotService

router = APIRouter(prefix="/assistant", tags=["assistant"])
copilot_service = CopilotService()


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    session_id: UUID | None = None
    profile_id: UUID | None = None

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("question must not be blank")
        return normalized


class SourceReference(BaseModel):
    record_id: str
    report_name: str | None
    report_date: str | None
    test_name: str | None


class ChatResponse(BaseModel):
    answer: str
    sources: list[SourceReference]
    sufficient_information: bool
    session_id: UUID


class ChatSessionMetadata(BaseModel):
    id: UUID
    user_id: UUID
    created_at: datetime
    updated_at: datetime


class ChatMessage(BaseModel):
    id: UUID
    session_id: UUID
    role: str
    content: str
    sources: list[SourceReference]
    created_at: datetime


class PaginationMetadata(BaseModel):
    limit: int
    offset: int
    total: int
    has_more: bool


class SessionListResponse(BaseModel):
    sessions: list[ChatSessionMetadata]
    count: int
    pagination: PaginationMetadata


class SessionHistoryResponse(BaseModel):
    session: ChatSessionMetadata
    messages: list[ChatMessage]
    count: int
    pagination: PaginationMetadata


class SessionCreateResponse(BaseModel):
    session: ChatSessionMetadata


@router.post("/chat", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
) -> dict[str, Any]:
    user_id = user["id"]
    conversation_history: list[dict[str, str]] = []
    if request.session_id is not None:
        conversation_history = ChatHistoryService.get_recent_messages_for_context(
            supabase, user_id, request.session_id
        )

    # Generate first. Gemini failures therefore do not create a session or messages.
    chat_kwargs: dict[str, Any] = {"conversation_history": conversation_history}
    if request.profile_id is not None:
        chat_kwargs["profile_id"] = request.profile_id
    result = copilot_service.chat(
        supabase,
        user_id,
        request.question,
        **chat_kwargs,
    )
    created_session = request.session_id is None
    session_id = request.session_id
    if session_id is None:
        session = ChatHistoryService.create_session(supabase, user_id)
        session_id = UUID(str(session["id"]))

    try:
        ChatHistoryService.persist_turn(
            supabase,
            session_id,
            request.question,
            result["answer"],
            result["sources"],
        )
    except Exception:
        if created_session:
            try:
                ChatHistoryService.delete_session(
                    supabase, user_id, session_id, missing_ok=True
                )
            except Exception:
                # Preserve the persistence error; the scoped delete is best-effort cleanup.
                pass
        raise

    return {**result, "session_id": session_id}


@router.get("/sessions", response_model=SessionListResponse)
def list_sessions(
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    return ChatHistoryService.list_sessions(supabase, user["id"], limit=limit, offset=offset)


@router.get("/sessions/{session_id}", response_model=SessionHistoryResponse)
def get_session(
    session_id: UUID,
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    return ChatHistoryService.get_session_history(
        supabase, user["id"], session_id, limit=limit, offset=offset
    )


@router.post(
    "/sessions",
    response_model=SessionCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_session(
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
) -> dict[str, Any]:
    return {"session": ChatHistoryService.create_session(supabase, user["id"])}


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    session_id: UUID,
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
) -> Response:
    ChatHistoryService.delete_session(supabase, user["id"], session_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
