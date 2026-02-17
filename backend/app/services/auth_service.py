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

from app.config import settings
from app.models.rti_models import User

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

async def get_or_create_user(db: AsyncSession, google_user: GoogleUser) -> User:
    """
    Find user by Google ID or email. Create new user if not found.
    Updates picture and name on every login for freshness.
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
        return user

    # Try to find by email (might have signed up via phone before)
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
        return user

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
    return user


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
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "name": user.full_name,
        "picture": user.picture_url or "",
        "is_admin": bool(getattr(user, "is_admin", False)),
        "iat": now,
        "exp": now + timedelta(hours=settings.JWT_EXPIRY_HOURS),
        "iss": "rti-mitra",
    }
    logger.info(f"Issuing JWT for user {user.email} (ID: {user.id}), expires at {payload['exp']}")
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
