import time
import uuid

from fastapi import APIRouter, Depends, HTTPException

from config import settings
from schemas import (
    AskRequest, AskResponse, SourceRef,
    ChatMessage, ChatHistoryResponse, DeleteResponse,
)
from utils.database import get_pool
from utils.jwt_utils import get_user_id
from utils.llm_errors import to_http_error
from utils.observability import log_answer, new_request_id
from utils.ratelimit import ask_limit
from utils.pipeline import answer_question
from utils.vectorStore import retrieve_chunks, get_chroma_client, create_collection, get_page_chunks

router = APIRouter()


def _retrieve(doc_id: str, question: str, top_k: int | None = None) -> list[dict]:
    client = get_chroma_client(settings.CHROMA_DIR)
    collection = create_collection(client, doc_id)
    return retrieve_chunks(
        question, collection,
        top_k=top_k or settings.TOP_K_RES,
        fetch_k=settings.FETCH_K,
        max_distance=settings.MAX_DISTANCE,
        mmr_lambda=settings.MMR_LAMBDA,
        hybrid=settings.HYBRID_SEARCH,
        rerank=settings.RERANK,
        min_rerank=settings.MIN_RERANK,
        neighbors=settings.NEIGHBORS,
    )


async def _owned_doc(conn, doc_id: str, user_id: str):
    """The document row if it belongs to this user, else 404 (same answer for 'not yours' and 'missing')."""
    doc = await conn.fetchrow(
        "SELECT doc_id, filename FROM documents WHERE doc_id = $1 AND user_id = $2", doc_id, user_id
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found. Please upload it first.")
    return doc


@router.post("/ask", response_model=AskResponse)
async def ask_quest(body: AskRequest, user_id: str = Depends(ask_limit)):
    pool = await get_pool()
    async with pool.acquire() as conn:
        await _owned_doc(conn, body.doc_id, user_id)

    if not settings.ANTHROPIC_API_KEY:
        raise HTTPException(status_code=400, detail="LLM API key not configured")

    request_id, started = new_request_id(), time.perf_counter()
    try:
        result = await answer_question(
            body.question,
            doc_id=body.doc_id,
            retrieve=lambda q, k=None: _retrieve(body.doc_id, q, k),
            get_page=lambda n: get_page_chunks(
                create_collection(get_chroma_client(settings.CHROMA_DIR), body.doc_id), n),
        )
        answer, chunks = result.answer, result.sources
        log_answer(request_id=request_id, doc_id=body.doc_id, user_id=user_id, started=started, result=result)

        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO chat_history (id, doc_id, question, answer, chunks_used)
                VALUES ($1, $2, $3, $4, $5)
                """,
                str(uuid.uuid4()), body.doc_id, body.question, answer, len(chunks),
            )

        return AskResponse(
            doc_id=body.doc_id,
            question=body.question,
            answer=answer,
            chunks_used=len(chunks),
            sources=[
                SourceRef(
                    page=c["page"],
                    chunk_idx=c["chunk_idx"],
                    score=round(1 - (c.get("distance") or 0.0), 3),
                )
                for c in chunks
            ],
            route=result.route,
            model=result.model,
            cached=result.cached,
            blocked=result.blocked,
            steps=result.steps,
            tools_used=result.tools_used,
            usage=result.usage,
        )
    except HTTPException:
        raise
    except Exception as e:
        # Claude outages, rate limits and timeouts get their own status codes; no raw exception text reaches the user
        raise to_http_error(e, request_id)


@router.get("/history/{doc_id}", response_model=ChatHistoryResponse)
async def get_chat_history(doc_id: str, user_id: str = Depends(get_user_id)):
    pool = await get_pool()
    async with pool.acquire() as conn:
        doc = await _owned_doc(conn, doc_id, user_id)
        rows = await conn.fetch(
            """
            SELECT id, question, answer, created_at as timestamp
            FROM chat_history
            WHERE doc_id = $1
            ORDER BY created_at ASC
            """,
            doc_id,
        )

    return ChatHistoryResponse(
        doc_id=doc_id,
        filename=doc["filename"],
        chat_history=[ChatMessage(**dict(row)) for row in rows],
    )


@router.delete("/history/{doc_id}", response_model=DeleteResponse)
async def clear_chat_history(doc_id: str, user_id: str = Depends(get_user_id)):
    pool = await get_pool()
    async with pool.acquire() as conn:
        await _owned_doc(conn, doc_id, user_id)
        await conn.execute("DELETE FROM chat_history WHERE doc_id = $1", doc_id)

    return DeleteResponse(message="Chat history cleared successfully")