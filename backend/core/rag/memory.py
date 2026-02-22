"""Redis-backed conversation memory with sliding window."""

import json
import uuid

import structlog
from redis.asyncio import Redis

from config import settings

logger = structlog.get_logger(__name__)

MEMORY_WINDOW = 10  # Max turns to keep
TTL_SECONDS = settings.conv_memory_ttl_hours * 3600


def _memory_key(tenant_id: str, conversation_id: str) -> str:
    return f"conv:{tenant_id}:{conversation_id}"


async def get_memory(
    redis: Redis, tenant_id: str, conversation_id: str
) -> list[dict[str, str]]:
    """Retrieve conversation history for a tenant's conversation.

    Returns list of {"role": "human"|"assistant", "content": "..."} dicts.
    """
    key = _memory_key(tenant_id, conversation_id)
    raw = await redis.get(key)
    if raw is None:
        return []
    turns: list[dict[str, str]] = json.loads(raw)
    return turns


async def save_turn(
    redis: Redis,
    tenant_id: str,
    conversation_id: str,
    human_msg: str,
    ai_msg: str,
) -> None:
    """Append a human/assistant turn and enforce the sliding window."""
    key = _memory_key(tenant_id, conversation_id)
    turns = await get_memory(redis, tenant_id, conversation_id)

    turns.append({"role": "human", "content": human_msg})
    turns.append({"role": "assistant", "content": ai_msg})

    # Keep only the last MEMORY_WINDOW turns (each turn = 2 messages)
    max_messages = MEMORY_WINDOW * 2
    if len(turns) > max_messages:
        turns = turns[-max_messages:]

    await redis.set(key, json.dumps(turns), ex=TTL_SECONDS)

    logger.info(
        "memory_saved",
        tenant_id=tenant_id,
        conversation_id=conversation_id,
        turn_count=len(turns) // 2,
    )


async def create_conversation(
    redis: Redis, tenant_id: str
) -> str:
    """Create a new conversation and return its ID."""
    conversation_id = str(uuid.uuid4())
    key = _memory_key(tenant_id, conversation_id)
    await redis.set(key, json.dumps([]), ex=TTL_SECONDS)

    logger.info(
        "conversation_created",
        tenant_id=tenant_id,
        conversation_id=conversation_id,
    )
    return conversation_id
