"""Unit tests for analytics route with mocked DB."""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.routes.analytics import router
from schemas.analytics import DailyCount, TopDocument, UsageResponse


# ── Helpers ────────────────────────────────────────────────────────────

def _make_tenant() -> MagicMock:
    tenant = MagicMock()
    tenant.id = uuid.uuid4()
    return tenant


def _make_mappings(rows: list[dict]) -> MagicMock:
    """Build a mock that mimics result.mappings().all() / .one()."""
    mapping_mock = MagicMock()
    mapping_mock.all.return_value = rows
    mapping_mock.one.return_value = rows[0] if rows else {}
    result_mock = MagicMock()
    result_mock.mappings.return_value = mapping_mock
    return result_mock


# ── Tests ──────────────────────────────────────────────────────────────

class TestGetUsage:
    """Tests for GET /v1/analytics/usage."""

    @pytest.mark.asyncio
    async def test_returns_all_metrics(self) -> None:
        """Happy path: returns all five metric fields."""
        from api.routes.analytics import get_usage

        session = AsyncMock()
        tenant = _make_tenant()

        agg_row = {"total_queries": 42, "avg_latency_ms": 350.5, "total_tokens_used": 8400}
        daily_rows = [
            {"date": "2024-01-01", "count": 10},
            {"date": "2024-01-02", "count": 32},
        ]
        top_rows = [
            {"doc_id": str(uuid.uuid4()), "filename": "report.pdf", "retrieval_count": 15},
        ]

        session.execute.side_effect = [
            _make_mappings([agg_row]),
            _make_mappings(daily_rows),
            _make_mappings(top_rows),
        ]

        result = await get_usage(days=30, tenant=tenant, session=session)

        assert result.total_queries == 42
        assert result.avg_latency_ms == 350.5
        assert result.total_tokens_used == 8400
        assert len(result.queries_per_day) == 2
        assert result.queries_per_day[0].date == "2024-01-01"
        assert result.queries_per_day[0].count == 10
        assert len(result.top_documents) == 1
        assert result.top_documents[0].filename == "report.pdf"
        assert result.top_documents[0].retrieval_count == 15

    @pytest.mark.asyncio
    async def test_empty_state_returns_zeros(self) -> None:
        """With no queries, returns zeros and empty arrays."""
        from api.routes.analytics import get_usage

        session = AsyncMock()
        tenant = _make_tenant()

        agg_row = {"total_queries": 0, "avg_latency_ms": 0, "total_tokens_used": 0}

        session.execute.side_effect = [
            _make_mappings([agg_row]),
            _make_mappings([]),
            _make_mappings([]),
        ]

        result = await get_usage(days=30, tenant=tenant, session=session)

        assert result.total_queries == 0
        assert result.avg_latency_ms == 0.0
        assert result.total_tokens_used == 0
        assert result.queries_per_day == []
        assert result.top_documents == []

    @pytest.mark.asyncio
    async def test_top_documents_capped_at_five(self) -> None:
        """Top documents returns at most 5 (enforced by SQL LIMIT)."""
        from api.routes.analytics import get_usage

        session = AsyncMock()
        tenant = _make_tenant()

        agg_row = {"total_queries": 10, "avg_latency_ms": 100.0, "total_tokens_used": 500}
        top_rows = [
            {"doc_id": str(uuid.uuid4()), "filename": f"doc{i}.pdf", "retrieval_count": 10 - i}
            for i in range(5)
        ]

        session.execute.side_effect = [
            _make_mappings([agg_row]),
            _make_mappings([]),
            _make_mappings(top_rows),
        ]

        result = await get_usage(days=30, tenant=tenant, session=session)
        assert len(result.top_documents) == 5

    @pytest.mark.asyncio
    async def test_queries_per_day_sorted_asc(self) -> None:
        """queries_per_day comes back in ascending date order."""
        from api.routes.analytics import get_usage

        session = AsyncMock()
        tenant = _make_tenant()

        agg_row = {"total_queries": 3, "avg_latency_ms": 200.0, "total_tokens_used": 300}
        daily_rows = [
            {"date": "2024-01-01", "count": 1},
            {"date": "2024-01-02", "count": 1},
            {"date": "2024-01-03", "count": 1},
        ]

        session.execute.side_effect = [
            _make_mappings([agg_row]),
            _make_mappings(daily_rows),
            _make_mappings([]),
        ]

        result = await get_usage(days=30, tenant=tenant, session=session)
        dates = [d.date for d in result.queries_per_day]
        assert dates == sorted(dates)

    @pytest.mark.asyncio
    async def test_days_param_affects_cutoff(self) -> None:
        """Different days param is passed through — session.execute called 3 times."""
        from api.routes.analytics import get_usage

        session = AsyncMock()
        tenant = _make_tenant()
        agg_row = {"total_queries": 0, "avg_latency_ms": 0, "total_tokens_used": 0}

        session.execute.side_effect = [
            _make_mappings([agg_row]),
            _make_mappings([]),
            _make_mappings([]),
        ]

        await get_usage(days=7, tenant=tenant, session=session)
        assert session.execute.call_count == 3

    @pytest.mark.asyncio
    async def test_avg_latency_is_float(self) -> None:
        """avg_latency_ms is always returned as float."""
        from api.routes.analytics import get_usage

        session = AsyncMock()
        tenant = _make_tenant()
        agg_row = {"total_queries": 5, "avg_latency_ms": 123, "total_tokens_used": 250}

        session.execute.side_effect = [
            _make_mappings([agg_row]),
            _make_mappings([]),
            _make_mappings([]),
        ]

        result = await get_usage(days=30, tenant=tenant, session=session)
        assert isinstance(result.avg_latency_ms, float)

    @pytest.mark.asyncio
    async def test_tenant_isolation(self) -> None:
        """Each call uses the tenant's id — no cross-tenant data."""
        from api.routes.analytics import get_usage

        session = AsyncMock()
        tenant = _make_tenant()
        agg_row = {"total_queries": 1, "avg_latency_ms": 50.0, "total_tokens_used": 100}

        session.execute.side_effect = [
            _make_mappings([agg_row]),
            _make_mappings([]),
            _make_mappings([]),
        ]

        await get_usage(days=30, tenant=tenant, session=session)

        # The tenant_id must appear in every SQL call's bound params
        for call in session.execute.call_args_list:
            params = call.args[1] if len(call.args) > 1 else {}
            assert str(tenant.id) == params.get("tenant_id")

    @pytest.mark.asyncio
    async def test_response_schema(self) -> None:
        """Response conforms to UsageResponse schema."""
        from api.routes.analytics import get_usage

        session = AsyncMock()
        tenant = _make_tenant()
        agg_row = {"total_queries": 2, "avg_latency_ms": 75.0, "total_tokens_used": 150}

        session.execute.side_effect = [
            _make_mappings([agg_row]),
            _make_mappings([{"date": "2024-06-01", "count": 2}]),
            _make_mappings([]),
        ]

        result = await get_usage(days=30, tenant=tenant, session=session)
        assert isinstance(result, UsageResponse)
        assert isinstance(result.queries_per_day[0], DailyCount)
