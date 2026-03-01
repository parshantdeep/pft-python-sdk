"""CLI for the Post Fiat Task Node Python SDK.

Entry point: ``pft`` (configured in pyproject.toml).

All commands read the JWT from the ``PFT_TASKNODE_JWT`` environment variable
and output JSON to stdout.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from typing import Any

import click

from pft_sdk.client import TaskNodeClient
from pft_sdk.exceptions import PFTError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_jwt() -> str:
    """Read JWT from environment, exit with helpful message if missing."""
    jwt = os.environ.get("PFT_TASKNODE_JWT", "").strip()
    if not jwt:
        click.echo(
            "Error: PFT_TASKNODE_JWT environment variable is not set.\n\n"
            "To fix:\n"
            '  export PFT_TASKNODE_JWT="<your-jwt>"\n\n'
            "Get your JWT from https://tasknode.postfiat.org:\n"
            "  Open DevTools (F12) -> Network tab -> copy Authorization header",
            err=True,
        )
        sys.exit(1)
    return jwt


def _get_base_url() -> str:
    return os.environ.get("PFT_TASKNODE_URL", "https://tasknode.postfiat.org").strip()


def _get_timeout() -> float:
    raw = os.environ.get("PFT_TASKNODE_TIMEOUT", "30").strip()
    try:
        return float(raw)
    except ValueError:
        return 30.0


def _make_client() -> TaskNodeClient:
    """Create a TaskNodeClient from environment variables."""
    return TaskNodeClient(
        jwt=_get_jwt(),
        base_url=_get_base_url(),
        timeout=_get_timeout(),
    )


def _print_json(data: Any) -> None:
    """Pretty-print JSON to stdout."""
    if hasattr(data, "model_dump"):
        data = data.model_dump(mode="json", by_alias=True, exclude_none=False)
    click.echo(json.dumps(data, indent=2, default=str))


def _run_async(coro: Any) -> Any:
    """Run an async coroutine in a new event loop."""
    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# CLI groups
# ---------------------------------------------------------------------------

@click.group()
@click.version_option(package_name="pft-python-sdk")
def main() -> None:
    """Post Fiat Task Node CLI.

    Interact with the Post Fiat Task Node API from the command line.
    All commands require the PFT_TASKNODE_JWT environment variable.
    """


# ---------------------------------------------------------------------------
# auth commands
# ---------------------------------------------------------------------------

@main.command("auth-status")
def auth_status() -> None:
    """Show account info and verify JWT validity."""
    async def _run() -> None:
        async with _make_client() as client:
            summary = await client.get_account_summary()
            _print_json(summary)

    try:
        _run_async(_run())
    except PFTError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


# ---------------------------------------------------------------------------
# tasks commands
# ---------------------------------------------------------------------------

@main.group("tasks")
def tasks_group() -> None:
    """Task management commands."""


@tasks_group.command("summary")
def tasks_summary() -> None:
    """Show task counts by status."""
    async def _run() -> None:
        async with _make_client() as client:
            summary = await client.get_tasks_summary()
            _print_json(summary)

    try:
        _run_async(_run())
    except PFTError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@tasks_group.command("list")
@click.option(
    "--status",
    default="outstanding",
    type=click.Choice(
        ["outstanding", "pending", "rewarded", "refused", "cancelled"],
        case_sensitive=False,
    ),
    help="Filter tasks by status.",
)
def tasks_list(status: str) -> None:
    """List tasks filtered by status."""
    async def _run() -> None:
        async with _make_client() as client:
            summary = await client.get_tasks_summary()
            tasks = summary.tasks.get(status, [])
            _print_json({"status": status, "count": len(tasks), "tasks": tasks})

    try:
        _run_async(_run())
    except PFTError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@tasks_group.command("get")
@click.argument("task_id")
def tasks_get(task_id: str) -> None:
    """Get full details for a specific task."""
    async def _run() -> None:
        async with _make_client() as client:
            task = await client.get_task(task_id)
            _print_json(task)

    try:
        _run_async(_run())
    except PFTError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@tasks_group.command("accept")
@click.argument("task_id")
def tasks_accept(task_id: str) -> None:
    """Accept a pending task."""
    async def _run() -> None:
        async with _make_client() as client:
            result = await client.accept_task(task_id)
            _print_json(result)

    try:
        _run_async(_run())
    except PFTError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


# ---------------------------------------------------------------------------
# chat commands
# ---------------------------------------------------------------------------

@main.group("chat")
def chat_group() -> None:
    """Chat and task request commands."""


@chat_group.command("send")
@click.option("--content", required=True, help="Message content.")
@click.option("--context", required=True, help="Context text about yourself / goals.")
@click.option("--wait", "wait_for_response", is_flag=True, help="Wait for assistant response.")
@click.option("--timeout", "timeout_ms", default=60000, type=int, help="Wait timeout in ms.")
def chat_send(content: str, context: str, wait_for_response: bool, timeout_ms: int) -> None:
    """Send a chat message, optionally wait for the assistant response.

    Use "magic phrases" to request tasks:

      pft chat send --content "request a network task: Build X" --context "..." --wait
    """
    async def _run() -> None:
        async with _make_client() as client:
            if wait_for_response:
                send_result, assistant_msg = await client.send_chat_and_wait(
                    content=content,
                    context_text=context,
                    timeout_ms=timeout_ms,
                )
                output: dict[str, Any] = {"user_message": send_result}
                if assistant_msg:
                    output["assistant_response"] = assistant_msg.model_dump(
                        mode="json", by_alias=True
                    )
                    # Check for task proposal
                    if (
                        assistant_msg.metadata
                        and assistant_msg.metadata.task
                        and assistant_msg.metadata.task.id
                    ):
                        task = assistant_msg.metadata.task
                        output["task_proposal"] = {
                            "task_id": task.id,
                            "title": task.title,
                            "description": task.description,
                            "pft_offer": task.pft_offer,
                            "verification_type": task.verification.type,
                            "status": task.status,
                        }
                        click.echo(
                            f"\n*** TASK PROPOSAL ***\n"
                            f"Task ID: {task.id}\n"
                            f"Title:   {task.title}\n"
                            f"PFT:     {task.pft_offer}\n"
                            f"\nTo accept: pft tasks accept {task.id}\n",
                            err=True,
                        )
                else:
                    output["assistant_response"] = None
                    click.echo("Timeout: no assistant response received.", err=True)
                _print_json(output)
            else:
                result = await client.send_chat(content, context)
                _print_json(result)

    try:
        _run_async(_run())
    except PFTError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@chat_group.command("list")
@click.option("--limit", default=10, type=int, help="Number of messages to fetch.")
def chat_list(limit: int) -> None:
    """List recent chat messages."""
    async def _run() -> None:
        async with _make_client() as client:
            messages = await client.list_chat(limit)
            _print_json({
                "messages": [
                    m.model_dump(mode="json", by_alias=True) for m in messages
                ]
            })

    try:
        _run_async(_run())
    except PFTError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


# ---------------------------------------------------------------------------
# evidence commands
# ---------------------------------------------------------------------------

@main.group("evidence")
def evidence_group() -> None:
    """Evidence upload and submission commands."""


@evidence_group.command("submit")
@click.option("--task-id", required=True, help="Task ID.")
@click.option(
    "--type",
    "evidence_type",
    required=True,
    type=click.Choice(["text", "url", "code"], case_sensitive=False),
    help="Evidence type.",
)
@click.option("--content", required=True, help="Evidence content (text, URL, or code).")
def evidence_submit(task_id: str, evidence_type: str, content: str) -> None:
    """Upload evidence for a task.

    This performs step 1 of the evidence flow (upload).  For the full flow
    including XRPL signing, use the Python API directly.
    """
    async def _run() -> None:
        async with _make_client() as client:
            # Get encryption pubkey
            account = await client.get_account_summary()
            pubkey = account.tasknode_encryption_pubkey

            result = await client.upload_evidence(
                task_id=task_id,
                verification_type=evidence_type,
                artifact=content,
                x25519_pubkey=pubkey,
            )
            _print_json(result)

    try:
        _run_async(_run())
    except PFTError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


# ---------------------------------------------------------------------------
# verify commands
# ---------------------------------------------------------------------------

@main.group("verify")
def verify_group() -> None:
    """Verification status and response commands."""


@verify_group.command("status")
@click.argument("task_id")
def verify_status(task_id: str) -> None:
    """Check verification status for a task."""
    async def _run() -> None:
        async with _make_client() as client:
            status = await client.get_verification_status(task_id)
            _print_json(status)

    try:
        _run_async(_run())
    except PFTError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@verify_group.command("respond")
@click.option("--task-id", required=True, help="Task ID.")
@click.option("--response", "response_text", required=True, help="Verification response text.")
@click.option(
    "--type",
    "verify_type",
    default="text",
    type=click.Choice(["text", "url", "code"], case_sensitive=False),
    help="Response type.",
)
def verify_respond(task_id: str, response_text: str, verify_type: str) -> None:
    """Respond to a verification question.

    This performs step 1 of the verification response flow (respond).
    For the full flow including XRPL signing, use the Python API directly.
    """
    async def _run() -> None:
        async with _make_client() as client:
            # Get encryption pubkey
            account = await client.get_account_summary()
            pubkey = account.tasknode_encryption_pubkey

            result = await client.respond_verification(
                task_id=task_id,
                verification_type=verify_type,
                response_text=response_text,
                x25519_pubkey=pubkey,
            )
            _print_json(result)

    try:
        _run_async(_run())
    except PFTError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    main()
