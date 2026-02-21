"""API key generation, hashing, and verification for tenant auth."""

import secrets

import bcrypt

# Prefix for all DocMind API keys
API_KEY_PREFIX = "dm_live_"
# Length of random portion (32 chars)
API_KEY_RANDOM_LENGTH = 32


def generate_api_key() -> str:
    """Generate a new API key with dm_live_ prefix + 32 random hex chars."""
    random_part = secrets.token_hex(API_KEY_RANDOM_LENGTH // 2)
    return f"{API_KEY_PREFIX}{random_part}"


def extract_prefix(api_key: str) -> str:
    """Extract the lookup prefix from an API key (prefix + first 8 chars of random part)."""
    return api_key[: len(API_KEY_PREFIX) + 8]


def hash_api_key(api_key: str) -> str:
    """Hash an API key using bcrypt."""
    return bcrypt.hashpw(api_key.encode(), bcrypt.gensalt()).decode()


def verify_api_key(plain_key: str, hashed_key: str) -> bool:
    """Verify a plaintext API key against a bcrypt hash."""
    return bcrypt.checkpw(plain_key.encode(), hashed_key.encode())
