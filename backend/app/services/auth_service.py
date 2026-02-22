"""
RTI Mitra — Authentication Service
Handles Google OAuth token verification, JWT issuing, and user upsert logic.

Flow:
  1. Frontend sends Google ID token (from Google Sign-In / One Tap)
  2. Backend verifies the token with Google's servers
  3. If valid, upsert user in DB (create if new, update if existing)
  4. Issue our own JWT for subsequent API calls
"""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import jwt, JWTError
from google.oauth2 import id_token as google_id_token
from google.auth.transport import requests as google_requests
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import random
import string

from app.config import settings
from app.models.rti_models import User, EmailOTP

import logging

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════
#  Google ID Token Verification
# ═══════════════════════════════════════════

class GoogleUser:
    """Parsed user data from a verified Google ID token."""
    def __init__(self, payload: dict):
        self.google_id: str = payload["sub"]
        self.email: str = payload["email"]
        self.email_verified: bool = payload.get("email_verified", False)
        self.full_name: str = payload.get("name", "")
        self.given_name: str = payload.get("given_name", "")
        self.family_name: str = payload.get("family_name", "")
        self.picture_url: str = payload.get("picture", "")
        self.locale: str = payload.get("locale", "en")


async def verify_google_token(credential: str) -> GoogleUser:
    """
    Verify a Google ID token and return the user info.
    Raises ValueError if the token is invalid.
    """
    try:
        payload = google_id_token.verify_oauth2_token(
            credential,
            google_requests.Request(),
            settings.GOOGLE_CLIENT_ID,
        )

        # Verify the issuer
        if payload["iss"] not in ("accounts.google.com", "https://accounts.google.com"):
            logger.warning(f"Invalid token issuer: {payload['iss']}")
            raise ValueError("Invalid token issuer")

        # Verify email is present
        if "email" not in payload:
            logger.warning("Email not found in token payload")
            raise ValueError("Email not found in token")

        return GoogleUser(payload)

    except Exception as e:
        logger.error(f"Google token verification failed: {str(e)}")
        raise ValueError(f"Invalid Google token: {str(e)}")


# ═══════════════════════════════════════════
#  User Upsert (Create or Login)
# ═══════════════════════════════════════════

async def get_or_create_user(db: AsyncSession, google_user: GoogleUser) -> tuple:
    """
    Find user by Google ID or email. Create new user if not found.
    Updates picture and name on every login for freshness.
    Returns (user, is_new_user) tuple.
    """
    # First, try to find by google_id
    result = await db.execute(
        select(User).where(User.google_id == google_user.google_id)
    )
    logger.info(f"Looking for user with Google ID: {google_user.google_id}")

    user = result.scalar_one_or_none()
    logger.info(f"User lookup by Google ID {'found' if user else 'not found'}")

    if user:
        # Existing Google user — update profile
        user.full_name = google_user.full_name
        user.picture_url = google_user.picture_url
        user.updated_at = datetime.utcnow()
        await db.flush()
        return user, False

    # Try to find by email (might have signed up via email OTP before)
    result = await db.execute(
        select(User).where(User.email == google_user.email)
    )
    user = result.scalar_one_or_none()

    if user:
        # Existing user by email — link Google account
        logger.info(f"Linking Google account for user with email: {google_user.email}")
        user.google_id = google_user.google_id
        user.picture_url = google_user.picture_url
        user.auth_provider = "google"
        user.full_name = google_user.full_name
        user.updated_at = datetime.utcnow()
        await db.flush()
        logger.info(f"Linked Google account for user {user.email} (ID: {user.id})")
        return user, False

    # Brand new user — create
    user = User(
        id=uuid.uuid4(),
        full_name=google_user.full_name,
        email=google_user.email,
        google_id=google_user.google_id,
        picture_url=google_user.picture_url,
        auth_provider="google",
        is_active=True,
    )
    db.add(user)
    await db.flush()
    logger.info(f"Created new user {user.email} (ID: {user.id})")
    return user, True


# ═══════════════════════════════════════════
#  Email OTP Authentication
# ═══════════════════════════════════════════

def generate_otp() -> str:
    """Generate a 6-digit numeric OTP."""
    return "".join(random.choices(string.digits, k=6))


async def create_email_otp(
    db: AsyncSession,
    email: str,
    purpose: str = "login",
    full_name: str | None = None,
) -> EmailOTP:
    """
    Create and store an OTP for the given email.
    Invalidates any previous unused OTPs for the same email+purpose.
    Returns the new OTP record.
    """
    from sqlalchemy import update

    # Invalidate old unused OTPs
    await db.execute(
        update(EmailOTP)
        .where(EmailOTP.email == email, EmailOTP.purpose == purpose, EmailOTP.is_used == False)
        .values(is_used=True)
    )

    otp_code = generate_otp()
    expires_at = datetime.utcnow() + timedelta(minutes=10)

    otp = EmailOTP(
        id=uuid.uuid4(),
        email=email.lower().strip(),
        otp_code=otp_code,
        purpose=purpose,
        full_name=full_name,
        expires_at=expires_at,
    )
    db.add(otp)
    await db.flush()
    logger.info(f"Created OTP for {email} (purpose={purpose})")
    return otp


async def verify_email_otp(
    db: AsyncSession,
    email: str,
    otp_code: str,
) -> EmailOTP | None:
    """
    Verify an OTP for the given email.
    Returns the OTP record if valid, None if invalid/expired.
    Increments attempt counter; marks used on success.
    """
    result = await db.execute(
        select(EmailOTP)
        .where(
            EmailOTP.email == email.lower().strip(),
            EmailOTP.is_used == False,
            EmailOTP.expires_at > datetime.utcnow(),
        )
        .order_by(EmailOTP.created_at.desc())
    )
    otp = result.scalar_one_or_none()

    if not otp:
        logger.warning(f"No valid OTP found for {email}")
        return None

    # Too many attempts
    if otp.attempts >= 5:
        logger.warning(f"OTP max attempts reached for {email}")
        otp.is_used = True
        await db.flush()
        return None

    otp.attempts += 1
    await db.flush()

    if otp.otp_code != otp_code:
        logger.warning(f"Invalid OTP attempt for {email} (attempt {otp.attempts})")
        return None

    # Success — mark as used
    otp.is_used = True
    await db.flush()
    logger.info(f"OTP verified for {email}")
    return otp


async def get_or_create_email_user(
    db: AsyncSession,
    email: str,
    full_name: str | None = None,
) -> tuple:
    """
    Find or create a user by email (for OTP auth).
    Returns (user, is_new_user).
    """
    result = await db.execute(
        select(User).where(User.email == email.lower().strip())
    )
    user = result.scalar_one_or_none()

    if user:
        user.updated_at = datetime.utcnow()
        # Update name if provided and user doesn't have one
        if full_name and (not user.full_name or user.full_name.startswith("User ")):
            user.full_name = full_name
        await db.flush()
        return user, False

    # New user
    user = User(
        id=uuid.uuid4(),
        full_name=full_name or f"User {email.split('@')[0]}",
        email=email.lower().strip(),
        auth_provider="email",
        is_active=True,
    )
    db.add(user)
    await db.flush()
    logger.info(f"Created email user {user.email} (ID: {user.id})")
    return user, True


# ═══════════════════════════════════════════
#  Test User (Temporary — Razorpay Inspection)
# ═══════════════════════════════════════════

async def get_or_create_test_user(db: AsyncSession, username: str) -> User:
    """
    Get or create a test user for password-based login.
    Temporary — for Razorpay inspection only.
    """
    email = f"{username}@rti-mitra.test"
    result = await db.execute(
        select(User).where(User.email == email)
    )
    user = result.scalar_one_or_none()

    if user:
        user.updated_at = datetime.utcnow()
        await db.flush()
        return user

    is_admin = username == "admin"
    user = User(
        id=uuid.uuid4(),
        full_name=f"Test User ({username})",
        email=email,
        auth_provider="local",
        is_active=True,
        is_admin=is_admin,
    )
    db.add(user)
    await db.flush()
    logger.info(f"Created test user {email} (admin={is_admin})")
    return user


# ═══════════════════════════════════════════
#  JWT Token Management
# ═══════════════════════════════════════════

def create_access_token(user: User) -> str:
    """
    Issue a JWT access token for the authenticated user.
    This is OUR token, not Google's — used for all subsequent API calls.
    """
    now = datetime.now(timezone.utc)
    iat = int(now.timestamp())
    exp = int((now + timedelta(hours=settings.JWT_EXPIRY_HOURS)).timestamp())
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "name": user.full_name,
        "picture": user.picture_url or "",
        "is_admin": bool(getattr(user, "is_admin", False)),
        "iat": iat,
        "exp": exp,
        "iss": "rti-mitra",
    }
    logger.info(f"Issuing JWT for user {user.email} (ID: {user.id}), expires_at={exp}")
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def verify_access_token(token: str) -> dict:
    """
    Verify and decode our JWT access token.
    Returns the payload dict. Raises JWTError if invalid.
    """
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require_exp": True, "require_sub": True},
        )
        logger.info(f"Verified JWT for user ID: {payload.get('sub')}, email: {payload.get('email')}")
        return payload
    except JWTError as e:
        logger.warning(f"Invalid access token: {str(e)}")
        raise ValueError(f"Invalid access token: {str(e)}")


# ═══════════════════════════════════════════
#  FastAPI Dependency — Get Current User
# ═══════════════════════════════════════════

async def get_current_user_from_token(token: str, db: AsyncSession) -> Optional[User]:
    """
    Decode JWT and fetch the corresponding user from DB.
    Returns None if token is invalid or user not found.
    """
    try:
        payload = verify_access_token(token)
        user_id = payload.get("sub")
        if not user_id:
            logger.warning("User ID not found in token payload")
            return None

        result = await db.execute(
            select(User).where(User.id == uuid.UUID(user_id))
        )
        logger.info(f"Fetched user from DB with ID: {user_id}")
        return result.scalar_one_or_none()
    except (ValueError, Exception) as e:
        logger.warning(f"Failed to get current user from token: {str(e)}")  
        return None
