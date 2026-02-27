"""
Navparv — Application Configuration
Loads settings from environment variables via pydantic-settings.
"""

from pathlib import Path
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    # ── App ──
    APP_ENV: str = "development"
    # Product / brand name (used in emails, PDFs, notifications)
    PRODUCT_NAME: str = "Navparv"
    # Canonical site URL (used in emails, PDFs, sitemaps)
    SITE_URL: str = "https://navparv.com"
    # Public site domain (used for emails, canonical URLs)
    SITE_DOMAIN: str = "navparv.com"
    # Frontend URL (where the Next.js app is hosted)
    FRONTEND_URL: str = "https://navparv.com"
    # CORS origins (comma-separated)
    CORS_ORIGINS: str = "https://navparv.com,https://www.navparv.com,http://localhost:3000,http://127.0.0.1:3000"
    # Contact/support email
    CONTACT_EMAIL: str = "contact@navparv.com"
    # ── Mail server (SMTP) ──
    MAIL_HOST: str = ""
    MAIL_PORT: int = 587
    MAIL_USER: str = ""
    MAIL_PASS: str = ""
    MAIL_FROM: Optional[str] = None
    # Optional HTTP API for sending mail (e.g. PurelyMail). If set, this will be used instead of SMTP.
    MAIL_API_URL: Optional[str] = None
    MAIL_API_KEY: Optional[str] = None

    # ── OpenAI ──
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o"

    # ── Database ──
    DATABASE_URL: str = ""

    # ── Razorpay ──
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""

    # ── Twilio ──
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_PHONE_NUMBER: str = ""
    TWILIO_WHATSAPP_NUMBER: str = ""

    # ── AWS S3 ──
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_S3_BUCKET: str = "rti-mitra-pdfs"
    AWS_REGION: str = "ap-south-1"

    # ── Google OAuth ──
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""

    # ── YouTube Data API ──
    YOUTUBE_API_KEY: str = ""

    # ── JWT ──
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRY_HOURS: int = 72

    # ── Rate Limiting ──
    RATE_LIMIT_PER_MINUTE: int = 10

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"

    @property
    def async_database_url(self) -> str:
        """Convert postgresql:// to postgresql+asyncpg:// for async SQLAlchemy."""
        url = self.DATABASE_URL
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        # Neon requires SSL; asyncpg uses 'ssl' param instead of 'sslmode'
        if "neon.tech" in url:
            # Remove sslmode and channel_binding params (not supported by asyncpg)
            import re
            url = re.sub(r'[&?]sslmode=[^&]*', '', url)
            url = re.sub(r'[&?]channel_binding=[^&]*', '', url)
            # Add ssl=require for asyncpg
            url = url + ('&' if '?' in url else '?') + 'ssl=require'
        return url

    def validate_production(self):
        """Fail loudly if critical secrets are missing in production."""
        if not self.is_production:
            return
        required = {
            "DATABASE_URL": self.DATABASE_URL,
            "JWT_SECRET_KEY": self.JWT_SECRET_KEY,
            "GOOGLE_CLIENT_ID": self.GOOGLE_CLIENT_ID,
            "OPENAI_API_KEY": self.OPENAI_API_KEY,
        }
        missing = [k for k, v in required.items() if not v]
        if missing:
            raise ValueError(f"Missing required production config: {', '.join(missing)}")

    class Config:
        env_file = (
            Path(__file__).resolve().parent / ".env",  # backend/app/.env
            ".env",  # fallback: backend/.env
        )
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()
