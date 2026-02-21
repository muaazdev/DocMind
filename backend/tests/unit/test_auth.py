"""Unit tests for API key generation, hashing, and verification."""

import pytest

from core.auth import (
    API_KEY_PREFIX,
    API_KEY_RANDOM_LENGTH,
    extract_prefix,
    generate_api_key,
    hash_api_key,
    verify_api_key,
)


class TestGenerateApiKey:
    def test_starts_with_prefix(self):
        key = generate_api_key()
        assert key.startswith(API_KEY_PREFIX)

    def test_correct_length(self):
        key = generate_api_key()
        expected_len = len(API_KEY_PREFIX) + API_KEY_RANDOM_LENGTH
        assert len(key) == expected_len

    def test_random_part_is_hex(self):
        key = generate_api_key()
        random_part = key[len(API_KEY_PREFIX) :]
        int(random_part, 16)  # Raises ValueError if not hex

    def test_generates_unique_keys(self):
        keys = {generate_api_key() for _ in range(100)}
        assert len(keys) == 100


class TestExtractPrefix:
    def test_returns_prefix_plus_first_8_chars(self):
        key = "dm_live_abcdef1234567890abcdef1234567890"
        prefix = extract_prefix(key)
        assert prefix == "dm_live_abcdef12"
        assert len(prefix) == 16

    def test_consistent_for_same_key(self):
        key = generate_api_key()
        assert extract_prefix(key) == extract_prefix(key)

    def test_different_keys_different_prefixes(self):
        # Extremely unlikely to collide with 8 hex chars
        keys = [generate_api_key() for _ in range(50)]
        prefixes = {extract_prefix(k) for k in keys}
        assert len(prefixes) == 50


class TestHashAndVerify:
    def test_hash_is_not_plaintext(self):
        key = generate_api_key()
        hashed = hash_api_key(key)
        assert hashed != key
        assert not hashed.startswith(API_KEY_PREFIX)

    def test_hash_is_bcrypt_format(self):
        key = generate_api_key()
        hashed = hash_api_key(key)
        assert hashed.startswith("$2b$")

    def test_verify_correct_key(self):
        key = generate_api_key()
        hashed = hash_api_key(key)
        assert verify_api_key(key, hashed) is True

    def test_verify_wrong_key(self):
        key1 = generate_api_key()
        key2 = generate_api_key()
        hashed = hash_api_key(key1)
        assert verify_api_key(key2, hashed) is False

    def test_different_hashes_for_same_key(self):
        key = generate_api_key()
        hash1 = hash_api_key(key)
        hash2 = hash_api_key(key)
        # bcrypt uses random salt, so hashes differ
        assert hash1 != hash2
        # But both verify
        assert verify_api_key(key, hash1) is True
        assert verify_api_key(key, hash2) is True
