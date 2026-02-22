"""
RTI Mitra — FastAPI Application Entrypoint

This is the main entry point for the backend API.
Run with: uvicorn app.main:app --reload --port 8000
   or:    python -m app.main
   or:    python app/main.py
"""

import sys
import time
import logging
from pathlib import Path

# Ensure the backend directory is on sys.path so `app` resolves as a package
_backend_dir = str(Path(__file__).resolve().parent.parent)
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from app.config import settings
from app.schemas.rti_schemas import HealthResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path

# Import routers
from app.routers.auth_router import router as auth_router
from app.routers.draft_router import router as draft_router
from app.routers.attachment_router import router as attachment_router
from app.routers.pio_router import router as pio_router
from app.routers.tracking_router import router as tracking_router
from app.routers.payment_router import router as payment_router
from app.routers.usage_router import router as usage_router
from app.routers.admin_router import router as admin_router
from app.routers.news_router import router as news_router
from app.routers.donation_router import router as donation_router
from app.routers.contact_router import router as contact_router
from app.routers.filing_router import router as filing_router
from app.routers.response_router import router as response_router
from app.routers.appeal_router import router as appeal_router
from app.routers.blog_router import router as blog_router
from app.routers.lawyer_router import router as lawyer_router
from app.routers.newsletter_router import router as newsletter_router


# ── Lifespan (startup/shutdown) ──

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown logic."""
    # Startup
    print("🚀 RTI Mitra API starting up...")
    print(f"   Environment: {settings.APP_ENV}")
    print(f"   OpenAI Model: {settings.OPENAI_MODEL}")
    print(f"   CORS Origins: {settings.cors_origin_list}")

    # In production, initialize DB tables via Alembic instead
    if not settings.is_production:
        try:
            # Import all ORM models so Base.metadata knows about them
            import app.models.rti_models  # noqa: F401
            from app.models.database import init_db

            db_host = settings.DATABASE_URL.split('@')[-1].split('/')[0] if '@' in settings.DATABASE_URL else 'unknown'
            print(f"   Connecting to DB: {db_host}")
            await init_db()
            print("   ✅ Database tables created successfully")
        except Exception as e:
            import traceback
            print(f"   ⚠️  Database init failed: {e}")
            traceback.print_exc()

    # Pre-warm the news cache so the first user doesn't wait for RSS fetches
    try:
        from app.services.news_service import fetch_rti_news
        await fetch_rti_news()
        print("   ✅ News cache pre-warmed")
    except Exception as e:
        print(f"   ⚠️  News cache pre-warm failed (non-critical): {e}")

    # Start reminder background task (checks once per 24 hours)
    import asyncio
    reminder_task = None
    try:
        from app.services.reminder_service import reminder_loop
        reminder_task = asyncio.create_task(reminder_loop(interval_hours=24))
        print("   \u2705 Reminder background task started (24h interval)")
    except Exception as e:
        print(f"   \u26a0\ufe0f  Reminder task failed to start (non-critical): {e}")

    yield

    # Shutdown
    if reminder_task:
        reminder_task.cancel()
    print("👋 RTI Mitra API shutting down...")


# ── App Factory ──

app = FastAPI(
    title="RTI Mitra API",
    description=(
        "AI-powered Legal-Tech platform for filing Right to Information (RTI) "
        "applications in India. Converts colloquial grievances into legally "
        "structured RTI applications using GPT-4o."
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# Serve local uploads directory in development
uploads_dir = Path(__file__).resolve().parents[1] / "uploads"
if uploads_dir.exists():
    app.mount("/uploads", StaticFiles(directory=str(uploads_dir)), name="uploads")


# ── CORS Middleware ──

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request Logging Middleware ──

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-5s  %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("rti-mitra")


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start = time.perf_counter()
        try:
            response = await call_next(request)
            elapsed = (time.perf_counter() - start) * 1000
            logger.info(
                "%s %s %s  %.0fms",
                request.method,
                request.url.path,
                response.status_code,
                elapsed,
            )
            return response
        except Exception as exc:
            elapsed = (time.perf_counter() - start) * 1000
            logger.error(
                "%s %s ERROR  %.0fms  %s",
                request.method,
                request.url.path,
                elapsed,
                exc,
            )
            raise


app.add_middleware(RequestLoggingMiddleware)


# ── Register Routers ──

app.include_router(auth_router, prefix="/api/v1")
app.include_router(draft_router, prefix="/api/v1")
app.include_router(pio_router, prefix="/api/v1")
app.include_router(attachment_router, prefix="/api/v1")
app.include_router(tracking_router, prefix="/api/v1")
app.include_router(payment_router, prefix="/api/v1")
app.include_router(usage_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")
app.include_router(news_router, prefix="/api/v1")
app.include_router(donation_router, prefix="/api/v1")
app.include_router(contact_router, prefix="/api/v1")
app.include_router(filing_router, prefix="/api/v1")
app.include_router(response_router, prefix="/api/v1")
app.include_router(appeal_router, prefix="/api/v1")
app.include_router(blog_router, prefix="/api/v1")
app.include_router(lawyer_router, prefix="/api/v1")
app.include_router(newsletter_router, prefix="/api/v1")


# ── Root & Health ──

@app.get("/", tags=["Health"])
async def root():
    """Root endpoint — basic info about the API."""
    return {
        "name": "RTI Mitra API",
        "version": "1.0.0",
        "description": "AI-powered RTI filing platform",
        "docs": "/docs",
        "endpoints": {
            "draft": "/api/v1/draft/generate",
            "preview": "/api/v1/draft/preview",
            "pdf": "/api/v1/draft/generate-pdf",
            "pio_search": "/api/v1/pio/search?q=",
            "pio_ai_search": "/api/v1/pio/ai-search?q=",
            "pio_directory": "/api/v1/pio/directory",
            "tracking": "/api/v1/track/applications",
            "payments": "/api/v1/payments/pricing",
            "usage": "/api/v1/usage/my-usage",
            "pricing": "/api/v1/usage/transparent-pricing",
        },
    }


@app.get("/health", response_model=HealthResponse, tags=["Health"])
async def health_check():
    """Health check endpoint for monitoring."""
    return HealthResponse(
        status="healthy",
        version="1.0.0",
        environment=settings.APP_ENV,
    )


# ── Run directly ──

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=not settings.is_production,
        log_level="info",
    )
