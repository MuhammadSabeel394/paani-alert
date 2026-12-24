from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.rate_limit import rate_limit
from app.db.database import get_db
from app.schemas.assistant import AssistantChatRequest, AssistantChatResponse
from app.services.gemini_service import chat_with_assistant

router = APIRouter(prefix="/api/assistant", tags=["Gemini AI Assistant"])


@router.post(
    "/chat",
    response_model=AssistantChatResponse,
    dependencies=[Depends(rate_limit("assistant_chat", 30, 60))],
)
def assistant_chat(payload: AssistantChatRequest, db: Session = Depends(get_db)):
    res = chat_with_assistant(
        db,
        message=payload.message,
        history=[{"role": t.role, "content": t.content} for t in payload.history],
        preferred_language=payload.preferred_language or "auto",
    )
    return AssistantChatResponse(**res)
