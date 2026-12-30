"""Investigator chat & SSE streaming schemas."""

from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    """Single message in multi-turn conversation history."""

    role: Literal["user", "assistant", "system"]
    content: str


class ChatRequest(BaseModel):
    """Input payload for POST /api/v1/chat."""

    message: str = Field(..., min_length=1)
    session_id: Optional[str] = None
    video_id: Optional[str] = None
    history: list[ChatMessage] = Field(default_factory=list)


class ChatCitation(BaseModel):
    """Grounded citation pointing to a specific frame/second/spot."""

    label: str
    session_id: Optional[str] = None
    video_id: Optional[str] = None
    frame_id: Optional[str] = None
    frame_idx: Optional[int] = None
    sec: int
    clock_time: Optional[str] = None
    spot_name: Optional[str] = None
    excerpt: str = ""


class ChatEvent(BaseModel):
    """SSE event emitted during grounded investigator agent streaming."""

    type: Literal["step", "citation", "token", "done", "error"]
    content: Optional[str] = None
    tool: Optional[str] = None
    tool_args: Optional[dict[str, Any]] = None
    citation: Optional[ChatCitation] = None
    answer: Optional[str] = None
    citations: list[ChatCitation] = Field(default_factory=list)
    grounded: bool = True
    refused: bool = False
    mode: Optional[str] = None
