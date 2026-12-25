import logging
from pathlib import Path, PureWindowsPath
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from backend.auth import get_current_user, require_role
from backend.config import DOCUMENT_STORAGE_DIR, MAX_DOCUMENT_SIZE_BYTES
from backend.database import get_db
from backend.models import LeaveDocument, LeaveRequest, User, UserRole
from backend.schemas import DocumentResponse
from backend.services.leave_service import get_authorized_manager_for_request

logger = logging.getLogger(__name__)
router = APIRouter(tags=["leave documents"])
AuthenticatedUser = Annotated[User, Depends(get_current_user)]
EmployeeUser = Annotated[User, Depends(require_role(UserRole.EMPLOYEE))]
DatabaseSession = Annotated[Session, Depends(get_db)]

ALLOWED_TYPES = {
    "application/pdf": (".pdf",),
    "image/jpeg": (".jpg", ".jpeg"),
    "image/png": (".png",),
}


def _validate_file(content_type: str, filename: str, content: bytes) -> None:
    allowed_extensions = ALLOWED_TYPES.get(content_type)
    if allowed_extensions is None or Path(filename).suffix.lower() not in allowed_extensions:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Upload a PDF, JPEG, or PNG document.",
        )
    signature_is_valid = (
        (content_type == "application/pdf" and content.startswith(b"%PDF-"))
        or (content_type == "image/jpeg" and content.startswith(b"\xff\xd8\xff"))
        or (
            content_type == "image/png"
            and content.startswith(b"\x89PNG\r\n\x1a\n")
        )
    )
    if not signature_is_valid:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="The file contents do not match the declared document type.",
        )


@router.post(
    "/documents/upload",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_leave_document(
    user: EmployeeUser,
    db: DatabaseSession,
    file: Annotated[UploadFile, File()],
) -> LeaveDocument:
    filename = PureWindowsPath(file.filename or "").name
    content = await file.read(MAX_DOCUMENT_SIZE_BYTES + 1)
    if not filename or len(content) > MAX_DOCUMENT_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Document must be no larger than {MAX_DOCUMENT_SIZE_BYTES} bytes.",
        )
    _validate_file(file.content_type or "", filename, content)

    storage_key = uuid4().hex
    storage_path = DOCUMENT_STORAGE_DIR / storage_key
    DOCUMENT_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    storage_path.write_bytes(content)
    document = LeaveDocument(
        uploaded_by=user.id,
        storage_key=storage_key,
        original_name=filename[:255],
        content_type=file.content_type,
        size_bytes=len(content),
    )
    db.add(document)
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        storage_path.unlink(missing_ok=True)
        logger.exception("Unable to save document metadata for employee %s", user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to save the uploaded document.",
        ) from None
    db.refresh(document)
    return document


@router.get("/documents/{document_id}/download")
def download_leave_document(
    document_id: int,
    user: AuthenticatedUser,
    db: DatabaseSession,
) -> FileResponse:
    document = db.get(LeaveDocument, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document was not found.")
    if document.uploaded_by != user.id:
        if user.role != UserRole.HR.value:
            if user.role != UserRole.MANAGER.value or document.leave_request_id is None:
                raise HTTPException(status_code=404, detail="Document was not found.")
            leave_request = db.scalar(
                select(LeaveRequest)
                .options(joinedload(LeaveRequest.leave_type))
                .where(LeaveRequest.id == document.leave_request_id)
            )
            if (
                leave_request is None
                or not get_authorized_manager_for_request(db, user, leave_request)
            ):
                raise HTTPException(status_code=404, detail="Document was not found.")

    path = (DOCUMENT_STORAGE_DIR / document.storage_key).resolve()
    if path.parent != DOCUMENT_STORAGE_DIR or not path.is_file():
        logger.error("Stored leave document is missing for document %s", document.id)
        raise HTTPException(status_code=404, detail="Document file is unavailable.")
    return FileResponse(
        path,
        media_type=document.content_type,
        filename=document.original_name,
    )
