"""Post Fiat Task Node Python SDK.

A production-quality async client for the Post Fiat Task Node REST API.

Usage::

    import asyncio
    from pft_sdk import TaskNodeClient

    async def main():
        async with TaskNodeClient(jwt="your-jwt-token") as client:
            summary = await client.get_account_summary()
            print(summary)

    asyncio.run(main())
"""

from pft_sdk.client import TaskNodeClient
from pft_sdk.exceptions import (
    PFTError,
    PFTAuthenticationError,
    PFTForbiddenError,
    PFTNotFoundError,
    PFTAPIError,
    PFTTimeoutError,
    PFTValidationError,
)
from pft_sdk.models import (
    AccountSummary,
    ChatMessage,
    ChatMessageMetadata,
    EvidenceUploadResult,
    TaskProposal,
    TaskRewardData,
    TasksSummary,
    TaskStep,
    TaskVerification,
    VerificationDebug,
    VerificationPayload,
    VerificationStatus,
    VerificationSubmission,
)

__version__ = "0.1.0"

__all__ = [
    # Client
    "TaskNodeClient",
    # Exceptions
    "PFTError",
    "PFTAuthenticationError",
    "PFTForbiddenError",
    "PFTNotFoundError",
    "PFTAPIError",
    "PFTTimeoutError",
    "PFTValidationError",
    # Models
    "AccountSummary",
    "ChatMessage",
    "ChatMessageMetadata",
    "EvidenceUploadResult",
    "TaskProposal",
    "TaskRewardData",
    "TasksSummary",
    "TaskStep",
    "TaskVerification",
    "VerificationDebug",
    "VerificationPayload",
    "VerificationStatus",
    "VerificationSubmission",
]
