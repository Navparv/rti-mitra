from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
import uuid
import os
from pathlib import Path
import logging

from app.models.database import get_db
from app.models.rti_models import Attachment, RTIApplication, User
from app.routers.auth_router import get_optional_user, get_current_user
from app.config import settings

router = APIRouter(prefix="/attachments", tags=["Attachments"])
logger = logging.getLogger(__name__)


@router.post("/", summary="Upload attachment (S3 or local)")
async def upload_attachment(
    file: UploadFile = File(...),
    application_number: str | None = Form(None),
    doc_name: str | None = Form(None),
    doc_description: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_optional_user),
):
    """Upload an attachment. If AWS is configured, upload to S3, otherwise save locally.
    Optionally provide `application_number` to attach to an existing draft/application.
    Returns JSON with `id` and `url`.
    """
    filename = file.filename or f"attachment-{uuid.uuid4()}"
    content_type = file.content_type

    # Read file bytes
    body = await file.read()

    s3_url = None
    s3_key = None

    # Try AWS S3 if credentials are present
    if settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY and settings.AWS_S3_BUCKET:
        try:
            import boto3
            s3 = boto3.client(
                "s3",
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=settings.AWS_REGION,
            )
            key = f"attachments/{uuid.uuid4()}_{filename}"
            s3.put_object(Bucket=settings.AWS_S3_BUCKET, Key=key, Body=body, ContentType=content_type or "application/octet-stream")
            s3_url = f"https://{settings.AWS_S3_BUCKET}.s3.{settings.AWS_REGION}.amazonaws.com/{key}"
            s3_key = key
        except Exception as e:
            logger.warning(f"S3 upload failed: {e}")

    # Fallback: save locally under backend/uploads/
    if not s3_url:
        uploads_dir = Path(__file__).resolve().parents[2] / "uploads"
        uploads_dir.mkdir(parents=True, exist_ok=True)
        safe_name = f"{uuid.uuid4()}_{filename}"
        local_path = uploads_dir / safe_name
        with open(local_path, "wb") as f:
            f.write(body)
        # Expose via a simple API route later; for now return path relative to server
        s3_url = f"/uploads/{safe_name}"
        s3_key = str(local_path)

    # Persist metadata
    attachment = Attachment(
        id=uuid.uuid4(),
        filename=filename,
        content_type=content_type,
        s3_key=s3_key,
        url=s3_url,
        uploaded_by=(user.id if user else None),
        doc_name=doc_name,
        doc_description=doc_description,
    )

    # If application_number provided, try to attach
    if application_number:
        from sqlalchemy import select as sa_select
        res = await db.execute(sa_select(RTIApplication).where(RTIApplication.application_number == application_number))
        app = res.scalar_one_or_none()
        if app:
            attachment.application_id = app.id

    db.add(attachment)
    await db.flush()

    # Try to extract plain text from common formats for LLM context
    extracted_text = None
    try:
        lower_name = filename.lower()
        # DOCX
        if lower_name.endswith('.docx'):
            from docx import Document
            import io
            doc = Document(io.BytesIO(body))
            paragraphs = [p.text for p in doc.paragraphs if p.text]
            extracted_text = "\n".join(paragraphs[:200])
        # PDF
        elif lower_name.endswith('.pdf') or (content_type and 'pdf' in content_type):
            try:
                from PyPDF2 import PdfReader
                import io
                reader = PdfReader(io.BytesIO(body))
                texts = []
                for p in reader.pages:
                    try:
                        texts.append(p.extract_text() or '')
                    except Exception:
                        continue
                extracted_text = "\n".join(t for t in texts if t)[:20000]
            except Exception:
                extracted_text = None
        # Plain text
        else:
            try:
                extracted_text = body.decode('utf-8', errors='ignore')[:20000]
            except Exception:
                extracted_text = None
    except Exception as e:
        logger.warning(f"Attachment text extraction failed: {e}")

    if extracted_text:
        attachment.text_content = extracted_text

    await db.commit()

    return {"id": str(attachment.id), "url": s3_url, "filename": filename, "doc_name": doc_name, "doc_description": doc_description, "text_content": attachment.text_content}
