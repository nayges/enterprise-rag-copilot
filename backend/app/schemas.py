"""Typed request/response schemas (Pydantic v2). These define the OpenAPI contract."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str
    is_admin: bool


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    display_name: str
    role: RoleOut


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    family_key: str
    title: str
    version: int
    is_current: bool
    effective_date: str | None
    classification: str
    source_filename: str
    mime_type: str
    char_count: int
    injection_flags: int
    superseded_by_id: int | None
    created_at: datetime
    roles: list[str] = []
    chunk_count: int = 0


class IngestOut(BaseModel):
    document: DocumentOut
    created: bool
    index_status: Literal["indexed", "pending"]
    superseded_id: int | None


class ChunkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    ordinal: int
    section: str
    text: str
    char_start: int
    char_end: int
    injection_flagged: bool


class AclUpdate(BaseModel):
    roles: list[str] = Field(min_length=1, max_length=20)


class ChatIn(BaseModel):
    message: str = Field(min_length=2, max_length=1000)
    conversation_id: int | None = None

    @field_validator("message")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("message is empty")
        return v


class CitationOut(BaseModel):
    id: int
    rank: int
    chunk_id: int
    document_id: int
    document_title: str
    document_version: int
    section: str
    quote: str
    verified: bool
    score: float


class CitationDetail(CitationOut):
    chunk_text: str
    quote_start: int
    quote_end: int
    family_key: str
    is_current: bool
    effective_date: str | None


class VersionNote(BaseModel):
    family_key: str
    current_version: int
    effective_date: str | None
    superseded_versions: list[int]


class MessageOut(BaseModel):
    id: int
    sender: Literal["user", "assistant"]
    content: str
    abstained: bool
    abstain_reason: str | None
    engine: str | None
    retrieval_mode: str | None
    latency_ms: float | None
    created_at: datetime
    citations: list[CitationOut] = []
    feedback: int | None = None


class ChatOut(BaseModel):
    conversation_id: int
    message: MessageOut
    version_notes: list[VersionNote] = []
    notes: list[str] = []
    query_flagged: bool = False


class ConversationOut(BaseModel):
    id: int
    title: str
    created_at: datetime
    message_count: int


class ConversationDetail(BaseModel):
    id: int
    title: str
    created_at: datetime
    messages: list[MessageOut]


class FeedbackIn(BaseModel):
    message_id: int
    rating: Literal[-1, 1]
    reason: Literal["helpful", "wrong", "incomplete", "outdated", "bad_citation", "should_abstain", "other"] | None = None
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackOut(BaseModel):
    id: int
    message_id: int
    rating: int
    reason: str | None
    comment: str | None
    updated: bool
