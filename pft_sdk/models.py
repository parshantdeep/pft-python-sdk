"""Pydantic models for Post Fiat Task Node API responses.

All models use ``model_config = ConfigDict(extra="allow")`` so that new fields
returned by the API do not cause validation errors. This makes the SDK
forward-compatible with API changes.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Task models
# ---------------------------------------------------------------------------


class TaskStep(BaseModel):
    """A single step within a task proposal."""

    model_config = ConfigDict(extra="allow")

    id: str = ""
    done: bool = False
    text: str = ""


class TaskVerification(BaseModel):
    """Verification requirements for a task."""

    model_config = ConfigDict(extra="allow")

    type: str = ""
    criteria: str = ""


class TaskProposal(BaseModel):
    """A task proposed or assigned by the Task Node.

    Fields like ``pft_offer``, ``status``, and ``verification`` are always
    present on the individual task endpoint (``/api/tasks/{id}``).  Reward
    fields (``reward_tier``, ``reward_score``, ``reward_summary``) are only
    populated on the summary endpoint.
    """

    model_config = ConfigDict(extra="allow")

    id: str = ""
    title: str = ""
    description: str = ""
    status: str = ""
    pft_offer: str = ""
    verification: TaskVerification = Field(default_factory=TaskVerification)
    steps: list[TaskStep] = Field(default_factory=list)
    task_category: str = ""
    alignment: str = ""

    # Reward fields (populated from summary endpoint)
    reward_tier: str | None = Field(default=None, alias="rewardTier")
    reward_score: str | None = Field(default=None, alias="rewardScore")
    reward_summary: str | None = Field(default=None, alias="rewardSummary")
    tx_hash: str | None = Field(default=None, alias="txHash")


class TaskRewardData(BaseModel):
    """Reward data for a completed task (from the summary endpoint)."""

    model_config = ConfigDict(extra="allow")

    id: str = ""
    title: str = ""
    pft: str = "0"
    reward_tier: str | None = Field(default=None, alias="rewardTier")
    reward_score: str | None = Field(default=None, alias="rewardScore")
    reward_summary: str | None = Field(default=None, alias="rewardSummary")
    tx_hash: str | None = Field(default=None, alias="txHash")
    status: str = ""


class TasksSummary(BaseModel):
    """Response from ``GET /api/tasks/summary``.

    The ``tasks`` dict maps status names (e.g. ``"outstanding"``,
    ``"rewarded"``) to lists of task objects.  The ``counts`` field is a
    convenience mapping of status -> count.
    """

    model_config = ConfigDict(extra="allow")

    tasks: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)
    counts: dict[str, int] = Field(default_factory=dict)

    def __init__(self, **data: Any) -> None:
        super().__init__(**data)
        # Auto-compute counts from tasks if not provided by the API.
        if not self.counts and self.tasks:
            self.counts = {status: len(items) for status, items in self.tasks.items()}


# ---------------------------------------------------------------------------
# Chat models
# ---------------------------------------------------------------------------


class ChatMessageMetadata(BaseModel):
    """Metadata attached to a chat message (may contain task proposals)."""

    model_config = ConfigDict(extra="allow")

    task: TaskProposal | None = None
    odv: dict[str, Any] | None = None


class ChatMessage(BaseModel):
    """A single chat message from the conversation history."""

    model_config = ConfigDict(extra="allow")

    id: str = ""
    role: str = ""  # "user" | "assistant"
    content: str = ""
    created_at: str = ""
    classification_tag: str | None = None
    metadata: ChatMessageMetadata | None = None


# ---------------------------------------------------------------------------
# Evidence models
# ---------------------------------------------------------------------------


class EvidenceUploadResult(BaseModel):
    """Response from ``POST /api/tasks/{taskId}/evidence``."""

    model_config = ConfigDict(extra="allow")

    cid: str | None = None
    evidence_id: str | None = None
    effective_verification_type: str | None = None
    evidence_transport: str | None = None
    gist_url: str | None = None
    source_file_name: str | None = None


# ---------------------------------------------------------------------------
# Verification models
# ---------------------------------------------------------------------------


class VerificationSubmission(BaseModel):
    """The ``submission`` block within a verification status response."""

    model_config = ConfigDict(extra="allow")

    id: str = ""
    verification_ask: str = ""
    verification_status: str = ""
    verification_response: str | None = None
    verification_requested_at: str | None = None
    verification_responded_at: str | None = None
    verification_tx_hash: str | None = None


class VerificationPayload(BaseModel):
    """Debug payload with the AI verifier's reasoning."""

    model_config = ConfigDict(extra="allow")

    assessment: str | None = None
    verification_ask: str | None = None
    why_this_ask: str | None = None
    value_to_user: str | None = None


class VerificationDebug(BaseModel):
    """Debug information included in verification status."""

    model_config = ConfigDict(extra="allow")

    verification_payload: VerificationPayload | None = None


class VerificationStatus(BaseModel):
    """Response from ``GET /api/tasks/{taskId}/verification``."""

    model_config = ConfigDict(extra="allow")

    submission: VerificationSubmission = Field(default_factory=VerificationSubmission)
    debug: VerificationDebug | None = None


# ---------------------------------------------------------------------------
# Account models
# ---------------------------------------------------------------------------


class AccountSummary(BaseModel):
    """Response from ``GET /api/account/summary``.

    The exact fields depend on the server version. Common fields include
    ``account``, ``pft_balance``, ``authenticated``, and
    ``tasknode_encryption_pubkey``.
    """

    model_config = ConfigDict(extra="allow")

    account: str | None = None
    pft_balance: float | None = None
    authenticated: bool | None = None
    tasknode_encryption_pubkey: str | None = None
    xrp_balance: float | None = None
