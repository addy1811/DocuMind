import asyncio
import os
import uuid

import aiofiles
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from config import settings
from schemas import DeleteResponse, DocumentListResponse, DocumentMeta, UploadResponse
from utils.database import get_pool
from utils.jwt_utils import get_user_id
from utils.pdfParser import chunk_pages, ext_pdf_pages
from utils.ratelimit import upload_limit
from utils.router import answer_cache
from utils.vectorStore import create_collection, del_collection, embed_store, get_chroma_client

router = APIRouter()


def valid_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in settings.ALLOWED_EXT


@router.post("/upload", response_model=UploadResponse, status_code=201)
async def upload_doc(file: UploadFile = File(...), user_id: str = Depends(upload_limit)):
    if not valid_file(file.filename or ""):
        raise HTTPException(status_code=400, detail="Only PDF files are allowed")

    file.file.seek(0, 2)  
    size_mb = file.file.tell() / (1024 * 1024)
    file.file.seek(0)    
    if size_mb > settings.MAX_LENGTH:
        raise HTTPException(status_code=400, detail=f"File is too large. Maximum size is {settings.MAX_LENGTH}MB")

    doc_id = str(uuid.uuid4())
    safe_filename = os.path.basename(file.filename).replace(" ", "_")  
    file_path = os.path.join(settings.UPLOAD_FOLDER, f"{doc_id}_{safe_filename}")

    async with aiofiles.open(file_path, "wb") as f:
        content = await file.read()
        await f.write(content)

    collection_created = False
    try:
        pages = await asyncio.to_thread(ext_pdf_pages, file_path)
        txt = "\n".join(p["text"] for p in pages)
        if not txt.strip():
            raise HTTPException(status_code=400, detail="Could not extract text. PDF may be scanned.")

        chunks = chunk_pages(pages, settings.PIECE_SIZE, settings.PIECE_OVERLAP)

        chroma_client = get_chroma_client(settings.CHROMA_DIR)
        collection = create_collection(chroma_client, doc_id)  
        collection_created = True
        await asyncio.to_thread(embed_store, chunks, collection, doc_id)

        pool = await get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO documents (doc_id, user_id, filename, file_path, chunk_count, char_count)
                VALUES ($1, $2, $3, $4, $5, $6)
                """,
                doc_id, user_id, safe_filename, file_path, len(chunks), len(txt),
            )

        return UploadResponse(
            message="Document uploaded and processed successfully",
            doc_id=doc_id,
            filename=safe_filename,
            chunk_count=len(chunks),
        )

    except Exception as e:
        if os.path.exists(file_path):
            os.remove(file_path)
        if collection_created:
            del_collection(get_chroma_client(settings.CHROMA_DIR), doc_id)
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=500, detail=f"Failed to process: {str(e)}")


@router.get("/", response_model=DocumentListResponse)
async def list_docs(user_id: str = Depends(get_user_id)):
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT doc_id, filename, chunk_count, char_count
            FROM documents
            WHERE user_id = $1
            ORDER BY created_at DESC
            """,
            user_id,
        )
    return DocumentListResponse(documents=[DocumentMeta(**dict(row)) for row in rows])


@router.delete("/{doc_id}", response_model=DeleteResponse)
async def delete_document(doc_id: str, user_id: str = Depends(get_user_id)):
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT file_path FROM documents WHERE doc_id = $1 AND user_id = $2", doc_id, user_id
        )
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")

        if os.path.exists(row["file_path"]):
            os.remove(row["file_path"])

        del_collection(get_chroma_client(settings.CHROMA_DIR), doc_id)
        answer_cache.invalidate_doc(doc_id)

        await conn.execute("DELETE FROM documents WHERE doc_id = $1 AND user_id = $2", doc_id, user_id)

    return DeleteResponse(message="Document deleted successfully")