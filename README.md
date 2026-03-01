# pft-python-sdk

A production-quality Python SDK for the [Post Fiat Task Node](https://tasknode.postfiat.org) REST API.

Provides both an **async Python client** and a **CLI tool** for interacting with the Task Node: managing tasks, sending chat messages, submitting evidence, and handling verification.

## Installation

```bash
# From source
pip install .

# Or in development mode
pip install -e ".[dev]"
```

## Quick Start

### Python API

```python
import asyncio
from pft_sdk import TaskNodeClient

async def main():
    async with TaskNodeClient(jwt="your-jwt-token") as client:
        # Check account
        account = await client.get_account_summary()
        print(f"Account: {account.account}")
        print(f"PFT Balance: {account.pft_balance}")

        # List tasks
        summary = await client.get_tasks_summary()
        for status, tasks in summary.tasks.items():
            print(f"{status}: {len(tasks)} tasks")

        # Get a specific task
        task = await client.get_task("task-id-here")
        print(f"Task: {task.title} ({task.status})")

        # Request a new task via chat
        send_result, response = await client.send_chat_and_wait(
            content="request a network task: Build a Python SDK for the API",
            context_text="I am a developer experienced with Python and REST APIs",
            timeout_ms=30000,
        )
        if response and response.metadata and response.metadata.task:
            proposed_task = response.metadata.task
            print(f"Proposed: {proposed_task.title} ({proposed_task.pft_offer} PFT)")

            # Accept the task
            await client.accept_task(proposed_task.id)

asyncio.run(main())
```

### Complete Task Lifecycle

```python
import asyncio
from pft_sdk import TaskNodeClient

async def full_task_loop():
    async with TaskNodeClient(jwt="your-jwt-token") as client:
        # 1. Request a task
        _, response = await client.send_chat_and_wait(
            content="request a network task: Analyze protocol metrics",
            context_text="Data analyst with Python expertise",
            timeout_ms=60000,
        )
        task = response.metadata.task
        print(f"Got task: {task.title}")

        # 2. Accept the task
        await client.accept_task(task.id)

        # 3. Upload evidence (after doing the work)
        account = await client.get_account_summary()
        evidence = await client.upload_evidence(
            task_id=task.id,
            verification_type="url",
            artifact="https://github.com/user/repo/pull/123",
            x25519_pubkey=account.tasknode_encryption_pubkey,
        )
        print(f"Evidence CID: {evidence.cid}")

        # 4. Prepare and sign XRPL pointer (requires wallet)
        pointer = await client.prepare_pointer(
            cid=evidence.cid,
            task_id=task.id,
        )
        # Sign pointer.tx_json with your XRPL wallet, get tx_hash...
        tx_hash = "YOUR_TX_HASH"

        # 5. Submit evidence with tx hash
        await client.submit_evidence(
            task_id=task.id,
            cid=evidence.cid,
            tx_hash=tx_hash,
            artifact_type="url",
            evidence_id=evidence.evidence_id,
        )

        # 6. Wait for and respond to verification
        import asyncio as aio
        for _ in range(20):
            status = await client.get_verification_status(task.id)
            if status.submission.verification_status == "awaiting_response":
                print(f"Question: {status.submission.verification_ask}")
                break
            await aio.sleep(15)

        # 7. Respond to verification
        respond_result = await client.respond_verification(
            task_id=task.id,
            verification_type="text",
            response_text="Here is my detailed response...",
            x25519_pubkey=account.tasknode_encryption_pubkey,
        )

        # 8. Sign and submit verification pointer (same pattern as evidence)
        # ...

asyncio.run(full_task_loop())
```

### Error Handling

```python
from pft_sdk import TaskNodeClient, PFTAuthenticationError, PFTNotFoundError, PFTError

async with TaskNodeClient(jwt="your-jwt") as client:
    try:
        task = await client.get_task("nonexistent-id")
    except PFTAuthenticationError:
        print("JWT expired! Get a new one from the Task Node.")
    except PFTNotFoundError:
        print("Task not found.")
    except PFTError as e:
        print(f"SDK error: {e}")
```

## CLI Usage

All CLI commands require the `PFT_TASKNODE_JWT` environment variable:

```bash
export PFT_TASKNODE_JWT="your-jwt-token"
```

### Authentication

```bash
# Check account status
pft auth-status
```

### Tasks

```bash
# View task summary (counts by status)
pft tasks summary

# List tasks by status
pft tasks list --status outstanding
pft tasks list --status rewarded

# Get full task details
pft tasks get TASK_ID

# Accept a pending task
pft tasks accept TASK_ID
```

### Chat

```bash
# Send a chat message
pft chat send --content "hello" --context "I am a developer"

# Request a task and wait for the proposal
pft chat send \
  --content "request a network task: Build a monitoring dashboard" \
  --context "Full-stack developer with React and Python experience" \
  --wait

# List recent messages
pft chat list --limit 20
```

### Evidence

```bash
# Submit URL evidence
pft evidence submit \
  --task-id TASK_ID \
  --type url \
  --content "https://github.com/user/repo/pull/123"

# Submit text evidence
pft evidence submit \
  --task-id TASK_ID \
  --type text \
  --content "Here is my analysis..."
```

### Verification

```bash
# Check verification status
pft verify status TASK_ID

# Respond to a verification question
pft verify respond \
  --task-id TASK_ID \
  --response "The answer to your question is..." \
  --type text
```

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `PFT_TASKNODE_JWT` | Yes | - | JWT token for API authentication |
| `PFT_TASKNODE_URL` | No | `https://tasknode.postfiat.org` | API base URL |
| `PFT_TASKNODE_TIMEOUT` | No | `30` | Request timeout in seconds |

## API Reference

### TaskNodeClient

The main entry point. Create via context manager:

```python
async with TaskNodeClient(jwt="...", base_url="...", timeout=30.0) as client:
    ...
```

#### Account

| Method | Returns | Description |
|--------|---------|-------------|
| `get_account_summary()` | `AccountSummary` | Account info, PFT balance, encryption key |

#### Tasks

| Method | Returns | Description |
|--------|---------|-------------|
| `get_tasks_summary()` | `TasksSummary` | All tasks grouped by status |
| `get_task(task_id)` | `TaskProposal` | Single task details |
| `get_task_reward_data(task_id)` | `TaskRewardData \| None` | Reward info from summary endpoint |
| `accept_task(task_id)` | `dict` | Accept a pending task |

#### Chat

| Method | Returns | Description |
|--------|---------|-------------|
| `send_chat(content, context_text, chat_type)` | `dict` | Send a message |
| `list_chat(limit)` | `list[ChatMessage]` | List recent messages |
| `send_chat_and_wait(content, context_text, timeout_ms)` | `tuple[dict, ChatMessage \| None]` | Send and poll for response |

#### Evidence

| Method | Returns | Description |
|--------|---------|-------------|
| `upload_evidence(task_id, verification_type, artifact, x25519_pubkey)` | `EvidenceUploadResult` | Upload evidence |
| `submit_evidence(task_id, cid, tx_hash, artifact_type, evidence_id)` | `dict` | Finalize after XRPL signing |

#### Verification

| Method | Returns | Description |
|--------|---------|-------------|
| `get_verification_status(task_id)` | `VerificationStatus` | Check verification state |
| `respond_verification(task_id, verification_type, response_text, x25519_pubkey)` | `dict` | Answer verification question |
| `submit_verification(task_id, cid, tx_hash, artifact_type, evidence_id)` | `dict` | Finalize after XRPL signing |

#### Pointers

| Method | Returns | Description |
|--------|---------|-------------|
| `prepare_pointer(cid, task_id, kind, schema, flags)` | `dict` | Get XRPL transaction to sign |

### Models

| Model | Description |
|-------|-------------|
| `AccountSummary` | Account address, balances, encryption key |
| `TaskProposal` | Task details including steps, verification, PFT offer |
| `TasksSummary` | Tasks grouped by status with counts |
| `TaskRewardData` | Reward tier, score, summary for completed tasks |
| `ChatMessage` | Chat message with metadata and optional task proposal |
| `EvidenceUploadResult` | CID and evidence ID from upload |
| `VerificationStatus` | Verification state, question, debug info |

### Exceptions

| Exception | When |
|-----------|------|
| `PFTError` | Base class for all SDK errors |
| `PFTAuthenticationError` | JWT expired or invalid (401) |
| `PFTForbiddenError` | Insufficient permissions (403) |
| `PFTNotFoundError` | Resource not found (404) |
| `PFTAPIError` | Other HTTP errors |
| `PFTTimeoutError` | Request or polling timeout |
| `PFTValidationError` | Invalid input parameters |

## Development

```bash
# Install with dev dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Type checking
mypy pft_sdk/

# Linting
ruff check pft_sdk/
```

## License

MIT
