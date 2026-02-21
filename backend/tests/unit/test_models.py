"""Unit tests for SQLAlchemy ORM models."""

import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import TIMESTAMP, Integer, String, Text, Float, Boolean, inspect
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID

from models import (
    Base,
    Chunk,
    Conversation,
    Document,
    EvalResult,
    Message,
    QueryLog,
    Tenant,
)


class TestBaseModel:
    """Test that all models inherit the correct base fields."""

    @pytest.mark.parametrize(
        "model_cls",
        [Tenant, Document, Chunk, Conversation, Message, QueryLog, EvalResult],
    )
    def test_has_id_field(self, model_cls):
        mapper = inspect(model_cls)
        assert "id" in mapper.columns.keys()
        col = mapper.columns["id"]
        assert isinstance(col.type, UUID)
        assert col.primary_key

    @pytest.mark.parametrize(
        "model_cls",
        [Tenant, Document, Chunk, Conversation, Message, QueryLog, EvalResult],
    )
    def test_has_timestamp_fields(self, model_cls):
        mapper = inspect(model_cls)
        for field in ("created_at", "updated_at"):
            assert field in mapper.columns.keys(), f"{model_cls.__name__} missing {field}"
            col = mapper.columns[field]
            assert isinstance(col.type, TIMESTAMP)
            assert col.type.timezone is True


class TestTenantModel:
    def test_table_name(self):
        assert Tenant.__tablename__ == "tenant"

    def test_columns(self):
        mapper = inspect(Tenant)
        cols = {c.key: c for c in mapper.columns}
        assert isinstance(cols["name"].type, String)
        assert isinstance(cols["api_key_hash"].type, String)
        assert cols["api_key_hash"].unique
        assert isinstance(cols["api_key_prefix"].type, String)
        assert cols["api_key_prefix"].unique
        assert isinstance(cols["is_active"].type, Boolean)

    def test_relationships(self):
        mapper = inspect(Tenant)
        rel_names = [r.key for r in mapper.relationships]
        assert "documents" in rel_names
        assert "conversations" in rel_names
        assert "query_logs" in rel_names
        assert "eval_results" in rel_names


class TestDocumentModel:
    def test_table_name(self):
        assert Document.__tablename__ == "document"

    def test_columns(self):
        mapper = inspect(Document)
        cols = {c.key: c for c in mapper.columns}
        assert isinstance(cols["tenant_id"].type, UUID)
        assert isinstance(cols["collection_name"].type, String)
        assert isinstance(cols["filename"].type, String)
        assert isinstance(cols["file_type"].type, String)
        assert isinstance(cols["file_size_bytes"].type, Integer)
        assert cols["page_count"].nullable
        assert cols["chunk_count"].nullable
        assert isinstance(cols["status"].type, String)
        assert cols["error_message"].nullable
        assert isinstance(cols["storage_path"].type, String)
        assert cols["processed_at"].nullable

    def test_relationships(self):
        mapper = inspect(Document)
        rel_names = [r.key for r in mapper.relationships]
        assert "tenant" in rel_names
        assert "chunks" in rel_names

    def test_indexes(self):
        indexes = {idx.name for idx in Document.__table__.indexes}
        assert "idx_document_tenant_id" in indexes
        assert "idx_document_status" in indexes


class TestChunkModel:
    def test_table_name(self):
        assert Chunk.__tablename__ == "chunk"

    def test_columns(self):
        mapper = inspect(Chunk)
        cols = {c.key: c for c in mapper.columns}
        assert isinstance(cols["document_id"].type, UUID)
        assert isinstance(cols["tenant_id"].type, UUID)
        assert isinstance(cols["chunk_index"].type, Integer)
        assert cols["page_number"].nullable
        assert isinstance(cols["text"].type, Text)
        assert isinstance(cols["token_count"].type, Integer)
        assert isinstance(cols["vector_id"].type, String)
        assert cols["vector_id"].unique

    def test_indexes(self):
        indexes = {idx.name for idx in Chunk.__table__.indexes}
        assert "idx_chunk_tenant_id" in indexes


class TestConversationModel:
    def test_table_name(self):
        assert Conversation.__tablename__ == "conversation"

    def test_columns(self):
        mapper = inspect(Conversation)
        cols = {c.key: c for c in mapper.columns}
        assert isinstance(cols["tenant_id"].type, UUID)
        assert isinstance(cols["collection_name"].type, String)
        assert cols["title"].nullable
        assert cols["last_message_at"].nullable

    def test_relationships(self):
        mapper = inspect(Conversation)
        rel_names = [r.key for r in mapper.relationships]
        assert "tenant" in rel_names
        assert "messages" in rel_names

    def test_indexes(self):
        indexes = {idx.name for idx in Conversation.__table__.indexes}
        assert "idx_conversation_tenant_id" in indexes


class TestMessageModel:
    def test_table_name(self):
        assert Message.__tablename__ == "message"

    def test_columns(self):
        mapper = inspect(Message)
        cols = {c.key: c for c in mapper.columns}
        assert isinstance(cols["conversation_id"].type, UUID)
        assert isinstance(cols["tenant_id"].type, UUID)
        assert isinstance(cols["role"].type, String)
        assert isinstance(cols["content"].type, Text)
        assert cols["citations"].nullable
        assert cols["tokens_used"].nullable
        assert cols["latency_ms"].nullable

    def test_relationships(self):
        mapper = inspect(Message)
        rel_names = [r.key for r in mapper.relationships]
        assert "conversation" in rel_names
        assert "query_log" in rel_names

    def test_indexes(self):
        indexes = {idx.name for idx in Message.__table__.indexes}
        assert "idx_message_conversation_id" in indexes


class TestQueryLogModel:
    def test_table_name(self):
        assert QueryLog.__tablename__ == "querylog"

    def test_columns(self):
        mapper = inspect(QueryLog)
        cols = {c.key: c for c in mapper.columns}
        assert isinstance(cols["tenant_id"].type, UUID)
        assert cols["message_id"].nullable
        assert isinstance(cols["query_text"].type, Text)
        assert isinstance(cols["retrieved_doc_ids"].type, ARRAY)
        assert isinstance(cols["tokens_used"].type, Integer)
        assert isinstance(cols["latency_ms"].type, Integer)

    def test_indexes(self):
        indexes = {idx.name for idx in QueryLog.__table__.indexes}
        assert "idx_querylog_tenant_created" in indexes


class TestEvalResultModel:
    def test_table_name(self):
        assert EvalResult.__tablename__ == "evalresult"

    def test_columns(self):
        mapper = inspect(EvalResult)
        cols = {c.key: c for c in mapper.columns}
        assert isinstance(cols["tenant_id"].type, UUID)
        assert isinstance(cols["collection_name"].type, String)
        assert isinstance(cols["sample_size"].type, Integer)
        assert isinstance(cols["faithfulness"].type, Float)
        assert isinstance(cols["answer_relevancy"].type, Float)
        assert isinstance(cols["context_precision"].type, Float)
        assert isinstance(cols["context_recall"].type, Float)

    def test_indexes(self):
        indexes = {idx.name for idx in EvalResult.__table__.indexes}
        assert "idx_evalresult_tenant_created" in indexes


class TestAllTablesRegistered:
    def test_metadata_has_all_tables(self):
        table_names = set(Base.metadata.tables.keys())
        expected = {"tenant", "document", "chunk", "conversation", "message", "querylog", "evalresult"}
        assert expected.issubset(table_names)
