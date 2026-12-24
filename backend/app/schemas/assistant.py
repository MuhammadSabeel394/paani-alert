from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class AssistantChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: List[ChatTurn] = Field(default_factory=list, max_length=12)
    preferred_language: Optional[Literal["auto", "en", "ur", "roman_ur"]] = "auto"


class ToolTraceItem(BaseModel):
    tool_name: str
    arguments: Dict[str, Any]
    summary: str


class AssistantChatResponse(BaseModel):
    reply: str
    detected_language: str
    ai_source: str
    provider_label: str = "Heuristic Fallback"
    model_name: str
    intent: str
    tools_used: List[ToolTraceItem] = []
    suggested_draft_report: Optional[Dict[str, Any]] = None
    quick_actions: List[Dict[str, str]] = []
    error_detail: Optional[str] = None
    disclaimer: str = "AI assistant uses read-only database tools and cannot modify records without authorized actions."
