"""Downloads documents as Word, PDF or Markdown files."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.concurrency import run_in_threadpool

from app.api.deps import SessionDep, require_access_code
from app.documents.markup import DocumentContent, to_markdown
from app.documents.pdf import to_pdf
from app.documents.word import to_word
from app.models import DocumentStatus, WrittenDocument

router = APIRouter(
    prefix="/api/documents", tags=["documents"], dependencies=[Depends(require_access_code)]
)

MEDIA_TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
    "md": "text/markdown; charset=utf-8",
}


@router.get("/{document_id}/{file_format}")
async def download(
    document_id: int, file_format: Literal["docx", "pdf", "md"], session: SessionDep
) -> Response:
    document = await session.get(WrittenDocument, document_id)
    if document is None or document.status != DocumentStatus.DONE:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    content = DocumentContent(
        title=document.title or "",
        details=document.details,
        text=document.content or "",
        sources=document.sources,
    )
    # Creating a file takes a moment and must not hold up the meetings.
    data = await run_in_threadpool(_create, content, file_format)
    return Response(
        data,
        media_type=MEDIA_TYPES[file_format],
        headers={"Content-Disposition": f'attachment; filename="document.{file_format}"'},
    )


def _create(content: DocumentContent, file_format: str) -> bytes:
    if file_format == "docx":
        return to_word(content)
    if file_format == "pdf":
        return to_pdf(content)
    return to_markdown(content).encode()
