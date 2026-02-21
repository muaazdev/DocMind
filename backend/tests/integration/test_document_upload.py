"""Integration tests for document upload, status, list, and delete endpoints."""

import io
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import *  # noqa: F401, F403 — import shared fixtures

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"


def _auth_headers(api_key: str) -> dict:
    return {"X-API-Key": api_key}


async def _create_tenant(client: AsyncClient) -> tuple[str, str]:
    """Helper to create a tenant and return (tenant_id, api_key)."""
    resp = await client.post("/v1/auth/tenants", json={"name": "Test Org"})
    data = resp.json()
    return data["tenant_id"], data["api_key"]


class TestUploadDocument:
    @pytest.mark.asyncio
    async def test_upload_returns_job_id(self, client: AsyncClient) -> None:
        _, api_key = await _create_tenant(client)

        sample_txt = b"Hello world. This is a test document for upload."
        resp = await client.post(
            "/v1/documents/upload",
            headers=_auth_headers(api_key),
            files={"file": ("test.txt", io.BytesIO(sample_txt), "text/plain")},
        )

        assert resp.status_code == 200
        data = resp.json()
        assert "job_id" in data
        assert "document_id" in data
        assert data["status"] == "processing"
        assert data["filename"] == "test.txt"

    @pytest.mark.asyncio
    async def test_upload_rejects_unsupported_type(self, client: AsyncClient) -> None:
        _, api_key = await _create_tenant(client)

        resp = await client.post(
            "/v1/documents/upload",
            headers=_auth_headers(api_key),
            files={"file": ("test.exe", io.BytesIO(b"MZ"), "application/octet-stream")},
        )

        assert resp.status_code == 400
        assert "UNSUPPORTED_FILE_TYPE" in resp.text

    @pytest.mark.asyncio
    async def test_upload_rejects_oversized_file(self, client: AsyncClient) -> None:
        _, api_key = await _create_tenant(client)

        # Create a file just over 50MB
        big_data = b"x" * (50 * 1024 * 1024 + 1)
        resp = await client.post(
            "/v1/documents/upload",
            headers=_auth_headers(api_key),
            files={"file": ("big.txt", io.BytesIO(big_data), "text/plain")},
        )

        assert resp.status_code == 400
        assert "FILE_TOO_LARGE" in resp.text

    @pytest.mark.asyncio
    async def test_upload_rejects_empty_file(self, client: AsyncClient) -> None:
        _, api_key = await _create_tenant(client)

        resp = await client.post(
            "/v1/documents/upload",
            headers=_auth_headers(api_key),
            files={"file": ("empty.txt", io.BytesIO(b""), "text/plain")},
        )

        assert resp.status_code == 400
        assert "EMPTY_FILE" in resp.text

    @pytest.mark.asyncio
    async def test_upload_requires_auth(self, client: AsyncClient) -> None:
        resp = await client.post(
            "/v1/documents/upload",
            files={"file": ("test.txt", io.BytesIO(b"hello"), "text/plain")},
        )
        assert resp.status_code == 401


class TestListDocuments:
    @pytest.mark.asyncio
    async def test_list_empty(self, client: AsyncClient) -> None:
        _, api_key = await _create_tenant(client)

        resp = await client.get(
            "/v1/documents",
            headers=_auth_headers(api_key),
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["documents"] == []
        assert data["total"] == 0

    @pytest.mark.asyncio
    async def test_list_after_upload(self, client: AsyncClient) -> None:
        _, api_key = await _create_tenant(client)

        await client.post(
            "/v1/documents/upload",
            headers=_auth_headers(api_key),
            files={"file": ("test.txt", io.BytesIO(b"Hello world"), "text/plain")},
        )

        resp = await client.get(
            "/v1/documents",
            headers=_auth_headers(api_key),
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["documents"][0]["filename"] == "test.txt"
        assert data["documents"][0]["status"] == "processing"

    @pytest.mark.asyncio
    async def test_tenant_isolation(self, client: AsyncClient) -> None:
        _, key_a = await _create_tenant(client)

        await client.post(
            "/v1/documents/upload",
            headers=_auth_headers(key_a),
            files={"file": ("a.txt", io.BytesIO(b"tenant A doc"), "text/plain")},
        )

        # Create second tenant
        resp = await client.post("/v1/auth/tenants", json={"name": "Org B"})
        key_b = resp.json()["api_key"]

        # Tenant B should see 0 documents
        resp = await client.get("/v1/documents", headers=_auth_headers(key_b))
        assert resp.json()["total"] == 0


class TestDeleteDocument:
    @pytest.mark.asyncio
    @patch("api.routes.documents.ChromaVectorStore")
    async def test_delete_document(
        self, mock_vs_class: MagicMock, client: AsyncClient
    ) -> None:
        mock_vs = MagicMock()
        mock_vs.delete_collection = AsyncMock()
        mock_vs_class.return_value = mock_vs

        _, api_key = await _create_tenant(client)

        # Upload a doc
        resp = await client.post(
            "/v1/documents/upload",
            headers=_auth_headers(api_key),
            files={"file": ("del.txt", io.BytesIO(b"delete me"), "text/plain")},
        )
        doc_id = resp.json()["document_id"]

        # Delete it
        resp = await client.delete(
            f"/v1/documents/{doc_id}",
            headers=_auth_headers(api_key),
        )
        assert resp.status_code == 204

        # Verify it's gone
        resp = await client.get("/v1/documents", headers=_auth_headers(api_key))
        assert resp.json()["total"] == 0

    @pytest.mark.asyncio
    async def test_delete_nonexistent_returns_404(self, client: AsyncClient) -> None:
        _, api_key = await _create_tenant(client)

        fake_id = str(uuid.uuid4())
        resp = await client.delete(
            f"/v1/documents/{fake_id}",
            headers=_auth_headers(api_key),
        )
        assert resp.status_code == 404
        assert "DOCUMENT_NOT_FOUND" in resp.text


class TestJobStatus:
    @pytest.mark.asyncio
    async def test_status_not_found(self, client: AsyncClient) -> None:
        _, api_key = await _create_tenant(client)

        resp = await client.get(
            f"/v1/documents/status/{uuid.uuid4()}",
            headers=_auth_headers(api_key),
        )
        assert resp.status_code == 404
        assert "JOB_NOT_FOUND" in resp.text
