"""Async HTTP client for the Post Fiat Task Node REST API.

Usage::

    async with TaskNodeClient(jwt="your-jwt") as client:
        account = await client.get_account_summary()
        tasks = await client.get_tasks_summary()

All methods return typed Pydantic models.  The client manages an
``httpx.AsyncClient`` internally and must be used as an async context manager
or closed explicitly via ``await client.close()``.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx

from pft_sdk.exceptions import (
    PFTAPIError,
    PFTAuthenticationError,
    PFTForbiddenError,
    PFTNotFoundError,
    PFTTimeoutError,
    PFTValidationError,
)
from pft_sdk.models import (
    AccountSummary,
    ChatMessage,
    EvidenceUploadResult,
    TaskProposal,
    TaskRewardData,
    TasksSummary,
    VerificationStatus,
)


def _require_non_empty(value: str | None, name: str) -> str:
    """Validate that a string parameter is non-empty."""
    if not value or not value.strip():
        raise PFTValidationError(name, "must be a non-empty string")
    return value.strip()


class TaskNodeClient:
    """Async client for the Post Fiat Task Node REST API.

    Args:
        jwt: Bearer token for authentication.  Obtain from
            https://tasknode.postfiat.org (DevTools -> Network -> Authorization).
        base_url: API base URL.  Defaults to the production Task Node.
        timeout: Request timeout in seconds.  Defaults to 30.

    Example::

        async with TaskNodeClient(jwt="eyJ...") as client:
            summary = await client.get_account_summary()
            print(summary.account, summary.pft_balance)
    """

    def __init__(
        self,
        jwt: str,
        base_url: str = "https://tasknode.postfiat.org",
        timeout: float = 30.0,
    ) -> None:
        if not jwt:
            raise PFTValidationError(
                "jwt", "JWT is required (set PFT_TASKNODE_JWT or pass jwt= parameter)"
            )
        self._jwt = jwt
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._client: httpx.AsyncClient | None = None

    # ------------------------------------------------------------------
    # Context manager
    # ------------------------------------------------------------------

    async def __aenter__(self) -> TaskNodeClient:
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=httpx.Timeout(self._timeout),
            headers={
                "Authorization": f"Bearer {self._jwt}",
                "Accept": "application/json",
            },
        )
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: Any,
    ) -> None:
        await self.close()

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_client(self) -> httpx.AsyncClient:
        """Return the active httpx client, creating one if needed."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                timeout=httpx.Timeout(self._timeout),
                headers={
                    "Authorization": f"Bearer {self._jwt}",
                    "Accept": "application/json",
                },
            )
        return self._client

    def _handle_error(self, response: httpx.Response, path: str = "") -> None:
        """Raise an appropriate exception for non-2xx responses."""
        text = response.text
        status = response.status_code

        if status == 401:
            raise PFTAuthenticationError(text[:500])
        if status == 403:
            raise PFTForbiddenError(text[:500])
        if status == 404:
            raise PFTNotFoundError(resource=path, detail=text[:500])
        raise PFTAPIError(status_code=status, response_text=text)

    async def _request_json(
        self, method: str, path: str, body: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Make a JSON request and return the parsed response."""
        client = self._get_client()
        kwargs: dict[str, Any] = {}
        if body is not None:
            kwargs["json"] = body

        try:
            response = await client.request(method, path, **kwargs)
        except httpx.TimeoutException as exc:
            raise PFTTimeoutError(operation=f"{method} {path}", timeout_seconds=self._timeout) from exc

        if response.status_code < 200 or response.status_code >= 300:
            self._handle_error(response, path)

        return response.json()  # type: ignore[no-any-return]

    async def _request_form(
        self, path: str, data: dict[str, str]
    ) -> dict[str, Any]:
        """Make a multipart form POST and return the parsed response."""
        client = self._get_client()

        try:
            response = await client.post(path, data=data)
        except httpx.TimeoutException as exc:
            raise PFTTimeoutError(operation=f"POST {path}", timeout_seconds=self._timeout) from exc

        if response.status_code < 200 or response.status_code >= 300:
            self._handle_error(response, path)

        return response.json()  # type: ignore[no-any-return]

    # ------------------------------------------------------------------
    # Account
    # ------------------------------------------------------------------

    async def get_account_summary(self) -> AccountSummary:
        """Fetch account summary including address, PFT balance, and encryption key.

        Returns:
            AccountSummary with fields like ``account``, ``pft_balance``,
            ``authenticated``, ``tasknode_encryption_pubkey``.

        Raises:
            PFTAuthenticationError: If JWT is expired or invalid.
        """
        data = await self._request_json("GET", "/api/account/summary")
        return AccountSummary.model_validate(data)

    # ------------------------------------------------------------------
    # Tasks
    # ------------------------------------------------------------------

    async def get_tasks_summary(self) -> TasksSummary:
        """Fetch task summary with tasks grouped by status.

        Returns:
            TasksSummary with ``tasks`` dict (status -> list of task dicts)
            and auto-computed ``counts``.
        """
        data = await self._request_json("GET", "/api/tasks/summary")
        return TasksSummary.model_validate(data)

    async def get_task(self, task_id: str) -> TaskProposal:
        """Fetch a single task by ID.

        Args:
            task_id: The task identifier.

        Returns:
            TaskProposal with full task details.

        Note:
            Reward fields (``reward_tier``, ``reward_score``, ``reward_summary``)
            are NOT populated on this endpoint.  Use ``get_tasks_summary()`` or
            ``get_task_reward_data()`` for reward information.
        """
        _require_non_empty(task_id, "task_id")
        data = await self._request_json("GET", f"/api/tasks/{task_id}")
        # The API wraps the task in {"task": {...}} on the individual endpoint.
        task_data = data.get("task", data)
        return TaskProposal.model_validate(task_data)

    async def get_task_reward_data(self, task_id: str) -> TaskRewardData | None:
        """Fetch reward data for a specific task from the summary endpoint.

        The individual task endpoint does not populate reward fields.  This
        method fetches the full summary and searches for the given task.

        Args:
            task_id: The task identifier.

        Returns:
            TaskRewardData if found, None otherwise.
        """
        _require_non_empty(task_id, "task_id")
        summary = await self.get_tasks_summary()
        for status, tasks in summary.tasks.items():
            for task in tasks:
                if task.get("id") == task_id:
                    return TaskRewardData.model_validate({
                        "id": task.get("id", ""),
                        "title": task.get("title", ""),
                        "pft": task.get("pft", "0"),
                        "rewardTier": task.get("rewardTier"),
                        "rewardScore": task.get("rewardScore"),
                        "rewardSummary": task.get("rewardSummary"),
                        "txHash": task.get("txHash"),
                        "status": task.get("status", status),
                    })
        return None

    async def accept_task(self, task_id: str) -> dict[str, Any]:
        """Accept a pending task.

        Args:
            task_id: The task identifier.

        Returns:
            Raw API response dict.
        """
        _require_non_empty(task_id, "task_id")
        return await self._request_json("POST", f"/api/tasks/{task_id}/accept")

    # ------------------------------------------------------------------
    # Chat
    # ------------------------------------------------------------------

    async def send_chat(
        self,
        content: str,
        context_text: str,
        chat_type: str = "chat",
    ) -> dict[str, Any]:
        """Send a chat message to the Task Node.

        Use "magic phrases" like ``"request a network task: Build X"`` to
        trigger task generation.

        Args:
            content: The message content.
            context_text: Context about yourself / your goals.
            chat_type: Message type (default ``"chat"``).

        Returns:
            Raw API response dict including the created message.
        """
        _require_non_empty(content, "content")
        _require_non_empty(context_text, "context_text")
        return await self._request_json("POST", "/api/chat/messages", {
            "content": content,
            "chat_type": chat_type,
            "context_text": context_text,
        })

    async def list_chat(self, limit: int = 10) -> list[ChatMessage]:
        """List recent chat messages.

        Args:
            limit: Maximum number of messages to return.

        Returns:
            List of ChatMessage objects, newest first.
        """
        data = await self._request_json("GET", f"/api/chat/messages?limit={limit}")
        messages_raw = data.get("messages", [])
        return [ChatMessage.model_validate(m) for m in messages_raw]

    async def send_chat_and_wait(
        self,
        content: str,
        context_text: str,
        timeout_ms: int = 60000,
        chat_type: str = "chat",
        poll_interval_ms: int = 3000,
    ) -> tuple[dict[str, Any], ChatMessage | None]:
        """Send a chat message and wait for the assistant response.

        Polls the chat endpoint until an assistant message newer than the
        sent message appears, or until timeout.

        Args:
            content: The message content.
            context_text: Context text.
            timeout_ms: Maximum wait time in milliseconds.
            chat_type: Message type.
            poll_interval_ms: Polling interval in milliseconds.

        Returns:
            Tuple of (send_result dict, assistant ChatMessage or None on timeout).
        """
        send_result = await self.send_chat(content, context_text, chat_type)

        # Extract the user message timestamp for comparison.
        user_msg = send_result.get("message", {})
        user_created_at = user_msg.get("created_at", "") if isinstance(user_msg, dict) else ""

        if not user_created_at:
            return send_result, None

        timeout_s = timeout_ms / 1000.0
        poll_s = poll_interval_ms / 1000.0
        elapsed = 0.0

        while elapsed < timeout_s:
            await asyncio.sleep(poll_s)
            elapsed += poll_s

            messages = await self.list_chat(5)
            for msg in messages:
                if msg.role == "assistant" and msg.created_at > user_created_at:
                    return send_result, msg

        return send_result, None

    # ------------------------------------------------------------------
    # Evidence
    # ------------------------------------------------------------------

    async def upload_evidence(
        self,
        task_id: str,
        verification_type: str,
        artifact: str,
        x25519_pubkey: str | None = None,
    ) -> EvidenceUploadResult:
        """Upload evidence for a task.

        For URL/text evidence, the artifact is automatically wrapped in the
        JSON format expected by the API (``{"url": "<content>"}`` etc.).

        Args:
            task_id: The task identifier.
            verification_type: Evidence type (``"text"``, ``"url"``, ``"code"``).
            artifact: The evidence content (URL, text, or code string).
            x25519_pubkey: Optional encryption public key from account summary.

        Returns:
            EvidenceUploadResult with ``cid`` and ``evidence_id``.
        """
        _require_non_empty(task_id, "task_id")
        _require_non_empty(verification_type, "verification_type")
        _require_non_empty(artifact, "artifact")

        # Wrap artifact in JSON format: {"<type>": "<content>"}
        artifact_json = json.dumps({verification_type: artifact})

        form_data: dict[str, str] = {
            "verification_type": verification_type,
            "artifact": artifact_json,
        }
        if x25519_pubkey:
            form_data["x25519_pubkey"] = x25519_pubkey

        data = await self._request_form(f"/api/tasks/{task_id}/evidence", form_data)

        result = EvidenceUploadResult.model_validate(data)
        result.effective_verification_type = verification_type
        result.evidence_transport = "inline"
        return result

    async def submit_evidence(
        self,
        task_id: str,
        cid: str,
        tx_hash: str,
        artifact_type: str,
        evidence_id: str,
    ) -> dict[str, Any]:
        """Submit evidence after XRPL transaction signing.

        This is step 2 of the evidence flow: after ``upload_evidence()``
        returns a CID, you sign an XRPL transaction and then call this
        endpoint to finalize the submission.

        Args:
            task_id: The task identifier.
            cid: Content identifier from evidence upload.
            tx_hash: XRPL transaction hash.
            artifact_type: The evidence type (must match upload).
            evidence_id: The evidence ID from upload.

        Returns:
            Raw API response dict.
        """
        _require_non_empty(task_id, "task_id")
        _require_non_empty(cid, "cid")
        _require_non_empty(tx_hash, "tx_hash")
        _require_non_empty(evidence_id, "evidence_id")

        return await self._request_json("POST", f"/api/tasks/{task_id}/submit", {
            "cid": cid,
            "tx_hash": tx_hash,
            "artifact_type": artifact_type,
            "evidence_id": evidence_id,
        })

    # ------------------------------------------------------------------
    # Verification
    # ------------------------------------------------------------------

    async def get_verification_status(self, task_id: str) -> VerificationStatus:
        """Get the current verification status for a task.

        Args:
            task_id: The task identifier.

        Returns:
            VerificationStatus with ``submission`` and optional ``debug`` info.
        """
        _require_non_empty(task_id, "task_id")
        data = await self._request_json("GET", f"/api/tasks/{task_id}/verification")
        return VerificationStatus.model_validate(data)

    async def respond_verification(
        self,
        task_id: str,
        verification_type: str,
        response_text: str,
        x25519_pubkey: str | None = None,
    ) -> dict[str, Any]:
        """Respond to a verification question.

        Args:
            task_id: The task identifier.
            verification_type: Response type (``"text"``, ``"url"``, ``"code"``).
            response_text: Your response to the verification question.
            x25519_pubkey: Optional encryption public key.

        Returns:
            Raw API response dict including ``evidence`` with CID.
        """
        _require_non_empty(task_id, "task_id")
        _require_non_empty(verification_type, "verification_type")
        _require_non_empty(response_text, "response_text")

        form_data: dict[str, str] = {
            "verification_type": verification_type,
            "response": response_text,
        }
        if x25519_pubkey:
            form_data["x25519_pubkey"] = x25519_pubkey

        return await self._request_form(
            f"/api/tasks/{task_id}/verification/respond", form_data
        )

    async def submit_verification(
        self,
        task_id: str,
        cid: str,
        tx_hash: str,
        artifact_type: str,
        evidence_id: str,
    ) -> dict[str, Any]:
        """Submit a verification response after XRPL transaction signing.

        Args:
            task_id: The task identifier.
            cid: Content identifier from verification response.
            tx_hash: XRPL transaction hash.
            artifact_type: The verification type.
            evidence_id: The evidence ID from the response.

        Returns:
            Raw API response dict.
        """
        _require_non_empty(task_id, "task_id")
        _require_non_empty(cid, "cid")
        _require_non_empty(tx_hash, "tx_hash")
        _require_non_empty(evidence_id, "evidence_id")

        return await self._request_json("POST", f"/api/tasks/{task_id}/verification/submit", {
            "cid": cid,
            "tx_hash": tx_hash,
            "artifact_type": artifact_type,
            "evidence_id": evidence_id,
        })

    # ------------------------------------------------------------------
    # Pointers
    # ------------------------------------------------------------------

    async def prepare_pointer(
        self,
        cid: str,
        task_id: str,
        kind: str = "TASK_SUBMISSION",
        schema: int = 1,
        flags: int = 1,
    ) -> dict[str, Any]:
        """Prepare an XRPL pointer transaction for signing.

        The server returns a ``tx_json`` Payment object that must be signed
        with the user's wallet and submitted to the XRPL.

        Args:
            cid: Content identifier (from evidence upload or verification response).
            task_id: The task identifier.
            kind: Pointer kind (default ``"TASK_SUBMISSION"``).
            schema: Pointer schema version (default 1).
            flags: Pointer flags (default 1).

        Returns:
            Dict with ``tx_json`` (an XRPL Payment transaction to sign).
        """
        _require_non_empty(cid, "cid")
        _require_non_empty(task_id, "task_id")

        return await self._request_json("POST", "/api/pointers/prepare", {
            "cid": cid,
            "task_id": task_id,
            "kind": kind,
            "schema": schema,
            "flags": flags,
        })
