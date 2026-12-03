"""Offline tests for the MCP server's input handling (no vector store, no model download)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("mcp")
import mcp_server                                       # noqa: E402

GOOD = "11111111-1111-4111-8111-111111111111"


def test_only_uuids_are_accepted_as_document_ids():
    assert mcp_server.valid_doc_id(GOOD.upper()) == GOOD
    for bad in ("../../etc/passwd", "", "not-a-uuid", GOOD + "x", GOOD[:-1], None):
        with pytest.raises(ValueError):
            mcp_server.valid_doc_id(bad)


def test_results_are_trimmed_and_carry_only_page_text_distance():
    out = mcp_server.shape([{"text": "x" * 5000, "page": 4, "chunk_idx": 9, "distance": 0.123456, "nearest": 0.1, "rrf": 1}])
    assert list(out[0]) == ["page", "text", "distance"]
    assert len(out[0]["text"]) == mcp_server.MAX_TEXT and out[0]["distance"] == 0.123


def test_the_three_tools_are_registered():
    import asyncio
    tools = asyncio.run(mcp_server.mcp.list_tools())
    assert {t.name for t in tools} == {"list_documents", "search_document", "get_page"}