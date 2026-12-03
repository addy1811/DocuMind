"""
DocuMind as an MCP server: lets Claude Desktop / Claude Code search your indexed PDFs.

MCP (Model Context Protocol) is the standard way to give Claude tools that live outside its own process.
This file shows the three things a good MCP server does:
  1. small, single-purpose tools with clear descriptions (the model chooses tools from these words)
  2. strict input validation (the model's arguments are untrusted input, exactly like a web form)
  3. results shaped for a model: short, labelled with their page, never a raw database dump

Run (stdio, started by the client):   python Backend/mcp_server.py
Register it for Claude Code with the .mcp.json at the project root.

SECURITY: this server has NO user login. It reads every document in the local vector store, so it is meant for
YOUR machine only. Do not expose it over the network without adding authentication first.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))      # so it also runs from the project root

try:
    from mcp.server.mcpserver import MCPServer as _Server            # mcp 2.x
except ImportError:                                                  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

mcp = _Server("documind")

_DOC_ID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
MAX_TEXT = 1200          # characters of a passage returned to the model


def valid_doc_id(doc_id: str) -> str:
    """Document ids are UUIDs. Anything else is rejected before it reaches the vector store."""
    if not isinstance(doc_id, str) or not _DOC_ID.match(doc_id):
        raise ValueError("doc_id must be a document id from list_documents (a UUID).")
    return doc_id.lower()


def shape(chunks: list[dict]) -> list[dict]:
    """What the model gets back: the page, the text, and how close the match is. Nothing else."""
    return [{"page": c["page"], "text": c["text"][:MAX_TEXT], "distance": round(c["distance"], 3) if c.get("distance") is not None else None}
            for c in chunks]


def _collection(doc_id: str):
    from config import settings
    from utils.vectorStore import create_collection, get_chroma_client
    return create_collection(get_chroma_client(settings.CHROMA_DIR), valid_doc_id(doc_id))


@mcp.tool()
def list_documents() -> list[dict]:
    """List the PDFs that have been indexed. Returns each document's id and how many passages it has.
    Call this first: the other tools need a doc_id from here."""
    from config import settings
    from utils.vectorStore import get_chroma_client
    client = get_chroma_client(settings.CHROMA_DIR)
    return [{"doc_id": c.name, "passages": c.count()} for c in client.list_collections()]


@mcp.tool()
def search_document(doc_id: str, query: str, top_k: int = 5) -> list[dict]:
    """Semantic + keyword search inside ONE document. Returns the best passages with their page numbers.
    Phrase the query the way the document would phrase it. Cite pages in your answer."""
    from config import settings
    from utils.vectorStore import retrieve_chunks
    top_k = max(1, min(int(top_k), 10))
    chunks = retrieve_chunks(query[:500], _collection(doc_id), top_k=top_k, fetch_k=settings.FETCH_K,
                             max_distance=settings.MAX_DISTANCE, mmr_lambda=settings.MMR_LAMBDA,
                             hybrid=settings.HYBRID_SEARCH, neighbors=settings.NEIGHBORS)
    return shape(chunks)


@mcp.tool()
def get_page(doc_id: str, page: int) -> list[dict]:
    """Read the full text of one page (1-based) of a document, in reading order."""
    from utils.vectorStore import get_page_chunks
    return shape(get_page_chunks(_collection(doc_id), max(1, int(page))))


if __name__ == "__main__":
    mcp.run()        