"""Request and response models shared by the HTTP route modules."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AiChatHistoryMessage(BaseModel):
    """One browser-held turn; histories are validated again by the chat service."""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class PipelineAiChatRequest(BaseModel):
    """Only chat text and an optional exact project code are browser-controlled."""

    model_config = ConfigDict(populate_by_name=True)

    question: str = Field(min_length=1, max_length=1000)
    project_code: str | None = Field(default=None, alias="projectCode", min_length=1, max_length=100)
    history: list[AiChatHistoryMessage] = Field(default_factory=list, max_length=12)
    conversation_id: str | None = Field(default=None, alias="conversationId", min_length=1, max_length=36)


class ReportRequest(BaseModel):
    """Only the requested report period and preview flag are caller-controlled."""

    model_config = ConfigDict(populate_by_name=True)

    period: str = Field(pattern="^(weekly|monthly)$")
    dry_run: bool = Field(default=False, alias="dryRun")


class GanttRequest(BaseModel):
    """Optional project filter for an F7 Gantt generation job."""

    model_config = ConfigDict(populate_by_name=True)

    project_code: str | None = Field(default=None, alias="projectCode", min_length=1, max_length=100)


class F7ExportRequest(BaseModel):
    """A bot/API export always names one project; there is no all-project request."""

    model_config = ConfigDict(populate_by_name=True)

    project_code: str = Field(alias="projectCode", min_length=1, max_length=100)


class PipelineDirectiveRequest(BaseModel):
    """A bounded management instruction saved against the visible snapshot."""

    content: str = Field(min_length=1, max_length=2000)


class F7TaskSyncRequest(BaseModel):
    """Payload mapped by YiDa form-event automation to the source instance."""

    model_config = ConfigDict(populate_by_name=True)

    form_instance_id: str = Field(alias="formInstanceId", min_length=1, max_length=200)
    event_type: str = Field(
        default="edited",
        alias="eventType",
        pattern="^(create|created|edit|edited|update|updated|delete|deleted|delete_success)$",
    )


class F7TaskBackfillRequest(BaseModel):
    """Explicit confirmation is required before a full F7-to-F8 materialization."""

    confirm: bool = False


class DingTalkAuthCodeRequest(BaseModel):
    """Short-lived auth code returned by the DingTalk H5 container."""

    model_config = ConfigDict(populate_by_name=True)

    auth_code: str = Field(alias="authCode", min_length=1, max_length=512)


class JobAccepted(BaseModel):
    """Response returned immediately after a durable queue write."""

    job_id: str = Field(serialization_alias="jobId")
    status: str
