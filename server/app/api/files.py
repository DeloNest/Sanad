"""نقطة نهاية رفع وتنزيل وتصدير الملفات والمستندات (Section 8.2 & Section 11.8)."""

import hashlib
import os
import re
import tempfile
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from fastapi import File as FastAPIFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_authenticated_actor
from app.config import settings
from app.db.base import get_db_session
from app.db.models import File

router = APIRouter(prefix="/v1/files", tags=["files"])


class FileUploadResponse(BaseModel):
    file_id: str
    filename: str
    size_bytes: int
    mime_type: str
    extracted_text: str | None = None
    indexed_chunks: int = 0
    is_image: bool = False
    created_at: str


@router.post("/upload", response_model=FileUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_file(
    file: UploadFile = FastAPIFile(...),
    actor: str = Depends(get_authenticated_actor),
    session: AsyncSession = Depends(get_db_session),
) -> FileUploadResponse:
    """استقبال ورفع ملف أو مستند من الويب أو الجوال واستخراج محتواه وربطه بسياق السكرتير."""
    _ = actor
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="الملف فارغ")

    size_bytes = len(content)
    if size_bytes > 50 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="حجم الملف يتجاوز الحد الأقصى المسموح (50MB)")

    sha256 = hashlib.sha256(content).hexdigest()
    raw_filename = file.filename or "uploaded_file"
    safe_filename = re.sub(r"[^\w\-.]", "_", raw_filename)
    file_id = f"file_{uuid.uuid4().hex[:12]}"

    upload_dir = Path(settings.exports_dir) / "uploads"
    try:
        upload_dir.mkdir(parents=True, exist_ok=True)
    except (PermissionError, OSError):
        upload_dir = Path(tempfile.gettempdir()) / "exports" / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
    target_path = upload_dir / f"{file_id}_{safe_filename}"

    with open(target_path, "wb") as f:
        f.write(content)

    mime_type = file.content_type or "application/octet-stream"

    # استخراج النص المبدئي من الملفات النصية وPDF وملفات Office (docx / xlsx / pptx)
    max_extract_chars = 24000
    extracted_text: str | None = None
    lower_name = safe_filename.lower()
    if any(
        mime_type.startswith(p) for p in ("text/", "application/json", "application/javascript")
    ) or lower_name.endswith(
        (
            ".txt",
            ".md",
            ".json",
            ".csv",
            ".log",
            ".yaml",
            ".yml",
            ".py",
            ".xml",
            ".html",
            ".ts",
            ".js",
        )
    ):
        try:
            decoded = content.decode("utf-8", errors="ignore")
            extracted_text = decoded[:max_extract_chars]
        except Exception:
            pass
    elif mime_type == "application/pdf" or lower_name.endswith(".pdf"):
        try:
            import io

            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(content))
            if getattr(reader, "is_encrypted", False):
                extracted_text = "[ملف PDF محمي بكلمة مرور — تعذر استخراج النص تلقائياً]"
            else:
                pdf_parts: list[str] = []
                total_len = 0
                for page_idx, page in enumerate(reader.pages[:80], start=1):
                    page_txt = (page.extract_text() or "").strip()
                    if page_txt:
                        chunk = f"[صفحة {page_idx}]\n{page_txt}"
                        pdf_parts.append(chunk)
                        total_len += len(chunk)
                        if total_len >= max_extract_chars:
                            break
                if pdf_parts:
                    extracted_text = "\n\n".join(pdf_parts)[:max_extract_chars]
        except Exception:
            pass
    elif lower_name.endswith(".docx"):
        try:
            import io

            from docx import Document

            doc = Document(io.BytesIO(content))
            extracted_text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())[
                :max_extract_chars
            ]
        except Exception:
            pass
    elif lower_name.endswith(".xlsx"):
        try:
            import io

            from openpyxl import load_workbook  # type: ignore[import-untyped]

            wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            rows_txt: list[str] = []
            for ws in wb.worksheets[:5]:
                for row in ws.iter_rows(max_row=120, values_only=True):
                    vals = [str(v) for v in row if v is not None]
                    if vals:
                        rows_txt.append(" | ".join(vals))
            extracted_text = "\n".join(rows_txt)[:max_extract_chars]
        except Exception:
            pass
    elif lower_name.endswith(".pptx"):
        try:
            import io

            from pptx import Presentation

            prs = Presentation(io.BytesIO(content))
            slides_txt: list[str] = []
            for slide in prs.slides:
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        slides_txt.append(shape.text.strip())
            extracted_text = "\n".join(slides_txt)[:max_extract_chars]
        except Exception:
            pass

    now = datetime.now(UTC)
    now_iso = now.isoformat()
    ttl_days = getattr(settings, "files_ttl_days", 30)
    expires_iso = (now + timedelta(days=ttl_days)).isoformat()

    db_file = File(
        id=file_id,
        path=str(target_path),
        mime=mime_type,
        sha256=sha256,
        size_bytes=size_bytes,
        created_at=now_iso,
        expires_at=expires_iso,
    )
    session.add(db_file)
    await session.flush()

    indexed_chunks = 0
    is_image = mime_type.startswith("image/") or lower_name.endswith(
        (".png", ".jpg", ".jpeg", ".webp", ".gif")
    )
    if extracted_text and not extracted_text.startswith("[ملف PDF محمي"):
        try:
            from app.core.rag.store import index_document

            indexed_chunks = await index_document(
                session=session,
                file_id=file_id,
                source_name=raw_filename,
                raw_text=extracted_text,
                workspace="general",
            )
        except Exception:  # noqa: BLE001
            indexed_chunks = 0

    await session.commit()

    return FileUploadResponse(
        file_id=file_id,
        filename=raw_filename,
        size_bytes=size_bytes,
        mime_type=mime_type,
        extracted_text=extracted_text,
        indexed_chunks=indexed_chunks,
        is_image=is_image,
        created_at=now_iso,
    )


@router.get("/{file_id}/download", response_class=FileResponse)
async def download_file(
    file_id: str,
    actor: str = Depends(get_authenticated_actor),
    session: AsyncSession = Depends(get_db_session),
) -> FileResponse:
    """تنزيل ملف رسمي تم توليده أو رفعه مسبقاً برابط آمن."""
    _ = actor
    stmt = select(File).where(File.id == file_id)
    res = await session.execute(stmt)
    file_record = res.scalar_one_or_none()

    if not file_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="الملف غير موجود أو منتهي الصلاحية",
        )

    if not os.path.exists(file_record.path):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="الملف غير موجود على القرص التخزيني",
        )

    filename = os.path.basename(file_record.path)
    # إزالة معرف file_id من اسم الملف عند التنزيل
    clean_display_name = re.sub(r"^file_[a-f0-9]+_", "", filename)
    return FileResponse(
        path=file_record.path,
        media_type=file_record.mime,
        filename=clean_display_name,
    )
