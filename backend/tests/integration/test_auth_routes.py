"""Integration tests for auth API routes."""

import pytest
import pytest_asyncio
from httpx import AsyncClient


@pytest.mark.asyncio
class TestCreateTenant:
    async def test_create_tenant_success(self, client: AsyncClient):
        resp = await client.post("/v1/auth/tenants", json={"name": "Acme Corp"})
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "Acme Corp"
        assert "tenant_id" in data
        assert data["api_key"].startswith("dm_live_")

    async def test_create_tenant_returns_unique_keys(self, client: AsyncClient):
        resp1 = await client.post("/v1/auth/tenants", json={"name": "Tenant A"})
        resp2 = await client.post("/v1/auth/tenants", json={"name": "Tenant B"})
        assert resp1.json()["api_key"] != resp2.json()["api_key"]
        assert resp1.json()["tenant_id"] != resp2.json()["tenant_id"]

    async def test_create_tenant_empty_name_fails(self, client: AsyncClient):
        resp = await client.post("/v1/auth/tenants", json={"name": ""})
        assert resp.status_code == 422

    async def test_create_tenant_missing_name_fails(self, client: AsyncClient):
        resp = await client.post("/v1/auth/tenants", json={})
        assert resp.status_code == 422


@pytest.mark.asyncio
class TestGetMe:
    async def test_me_with_valid_key(self, client: AsyncClient):
        # Create a tenant first
        create_resp = await client.post("/v1/auth/tenants", json={"name": "Auth Test"})
        api_key = create_resp.json()["api_key"]
        tenant_id = create_resp.json()["tenant_id"]

        # Use the key to access /me
        resp = await client.get("/v1/auth/me", headers={"X-API-Key": api_key})
        assert resp.status_code == 200
        data = resp.json()
        assert data["tenant_id"] == tenant_id
        assert data["name"] == "Auth Test"
        assert data["is_active"] is True
        assert "created_at" in data

    async def test_me_without_key_returns_401(self, client: AsyncClient):
        resp = await client.get("/v1/auth/me")
        assert resp.status_code == 401
        data = resp.json()["detail"]["error"]
        assert data["code"] == "MISSING_API_KEY"

    async def test_me_with_invalid_key_returns_401(self, client: AsyncClient):
        resp = await client.get(
            "/v1/auth/me", headers={"X-API-Key": "dm_live_0000000000000000deadbeef12345678"}
        )
        assert resp.status_code == 401
        data = resp.json()["detail"]["error"]
        assert data["code"] == "INVALID_API_KEY"

    async def test_me_with_garbage_key_returns_401(self, client: AsyncClient):
        resp = await client.get("/v1/auth/me", headers={"X-API-Key": "not-a-real-key"})
        assert resp.status_code == 401


@pytest.mark.asyncio
class TestCrossTenantIsolation:
    async def test_tenant_cannot_use_other_key(self, client: AsyncClient):
        # Create two tenants
        resp1 = await client.post("/v1/auth/tenants", json={"name": "Tenant One"})
        resp2 = await client.post("/v1/auth/tenants", json={"name": "Tenant Two"})
        key1 = resp1.json()["api_key"]
        key2 = resp2.json()["api_key"]
        id1 = resp1.json()["tenant_id"]
        id2 = resp2.json()["tenant_id"]

        # Key 1 returns Tenant One
        me1 = await client.get("/v1/auth/me", headers={"X-API-Key": key1})
        assert me1.json()["tenant_id"] == id1
        assert me1.json()["name"] == "Tenant One"

        # Key 2 returns Tenant Two
        me2 = await client.get("/v1/auth/me", headers={"X-API-Key": key2})
        assert me2.json()["tenant_id"] == id2
        assert me2.json()["name"] == "Tenant Two"

        # Keys are not interchangeable — each returns its own tenant
        assert me1.json()["tenant_id"] != me2.json()["tenant_id"]
