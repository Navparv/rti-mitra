"""
Blog router – public listing/reading + admin CRUD for blog posts.
"""

from datetime import datetime
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db
from app.models.rti_models import BlogPost
from app.schemas.rti_schemas import (
    BlogPostCreate,
    BlogPostUpdate,
    BlogPostResponse,
    BlogPostListResponse,
)
from app.routers.auth_router import get_current_user
from app.routers.admin_router import require_admin
from app.config import settings

router = APIRouter(prefix="/blog", tags=["Blog"])


def _post_to_response(post: BlogPost) -> BlogPostResponse:
    return BlogPostResponse(
        id=str(post.id),
        slug=post.slug,
        title=post.title,
        excerpt=post.excerpt,
        content=post.content,
        category=post.category,
        tags=post.tags or [],
        meta_title=post.meta_title,
        meta_description=post.meta_description,
        featured_image=post.featured_image,
        author=post.author,
        status=post.status,
        published_at=post.published_at.isoformat() if post.published_at else None,
        created_at=post.created_at.isoformat() if post.created_at else None,
        updated_at=post.updated_at.isoformat() if post.updated_at else None,
    )


# ── Public endpoints ──


@router.get("/posts", response_model=BlogPostListResponse)
async def list_posts(
    category: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    """List published blog posts with optional category/search filter."""
    query = select(BlogPost).where(BlogPost.status == "published")
    count_query = select(func.count(BlogPost.id)).where(BlogPost.status == "published")

    if category:
        query = query.where(BlogPost.category == category)
        count_query = count_query.where(BlogPost.category == category)

    if search:
        pattern = f"%{search}%"
        query = query.where(
            (BlogPost.title.ilike(pattern))
            | (BlogPost.excerpt.ilike(pattern))
            | (BlogPost.content.ilike(pattern))
        )
        count_query = count_query.where(
            (BlogPost.title.ilike(pattern))
            | (BlogPost.excerpt.ilike(pattern))
            | (BlogPost.content.ilike(pattern))
        )

    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    query = query.order_by(desc(BlogPost.published_at)).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    posts = result.scalars().all()

    return BlogPostListResponse(
        posts=[_post_to_response(p) for p in posts],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/posts/{slug}", response_model=BlogPostResponse)
async def get_post(slug: str, db: AsyncSession = Depends(get_db)):
    """Get a single published blog post by slug."""
    result = await db.execute(
        select(BlogPost).where(BlogPost.slug == slug, BlogPost.status == "published")
    )
    post = result.scalars().first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    return _post_to_response(post)


@router.get("/categories")
async def list_categories(db: AsyncSession = Depends(get_db)):
    """Get all categories with post counts."""
    result = await db.execute(
        select(BlogPost.category, func.count(BlogPost.id))
        .where(BlogPost.status == "published")
        .group_by(BlogPost.category)
        .order_by(func.count(BlogPost.id).desc())
    )
    rows = result.all()
    return [{"category": row[0], "count": row[1]} for row in rows]


# ── Admin endpoints ──


@router.get("/admin/posts", response_model=BlogPostListResponse)
async def admin_list_posts(
    category: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    admin=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List ALL blog posts (admin only) – includes drafts."""
    query = select(BlogPost)
    count_query = select(func.count(BlogPost.id))

    if status:
        query = query.where(BlogPost.status == status)
        count_query = count_query.where(BlogPost.status == status)

    if category:
        query = query.where(BlogPost.category == category)
        count_query = count_query.where(BlogPost.category == category)

    if search:
        pattern = f"%{search}%"
        filt = (BlogPost.title.ilike(pattern)) | (BlogPost.slug.ilike(pattern))
        query = query.where(filt)
        count_query = count_query.where(filt)

    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    query = (
        query.order_by(desc(BlogPost.updated_at), desc(BlogPost.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    result = await db.execute(query)
    posts = result.scalars().all()

    return BlogPostListResponse(
        posts=[_post_to_response(p) for p in posts],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/posts", response_model=BlogPostResponse)
async def create_post(
    body: BlogPostCreate,
    admin=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Create a new blog post (admin only)."""
    # Check slug uniqueness
    existing = await db.execute(select(BlogPost).where(BlogPost.slug == body.slug))
    if existing.scalars().first():
        raise HTTPException(status_code=400, detail="A post with this slug already exists")

    post = BlogPost(
        id=uuid4(),
        slug=body.slug,
        title=body.title,
        excerpt=body.excerpt,
        content=body.content,
        category=body.category,
        tags=body.tags or [],
        meta_title=body.meta_title or body.title[:200],
        meta_description=body.meta_description or (body.excerpt or "")[:500],
        featured_image=body.featured_image,
        author=body.author,
        status=body.status,
        published_at=datetime.utcnow() if body.status == "published" else None,
    )
    db.add(post)
    await db.commit()
    await db.refresh(post)
    return _post_to_response(post)


@router.put("/posts/{slug}", response_model=BlogPostResponse)
async def update_post(
    slug: str,
    body: BlogPostUpdate,
    admin=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Update a blog post (admin only)."""
    result = await db.execute(select(BlogPost).where(BlogPost.slug == slug))
    post = result.scalars().first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(post, field, value)

    # Auto set published_at when publishing
    if body.status == "published" and not post.published_at:
        post.published_at = datetime.utcnow()

    post.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(post)
    return _post_to_response(post)


@router.delete("/posts/{slug}")
async def delete_post(
    slug: str,
    admin=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Delete a blog post (admin only)."""
    result = await db.execute(select(BlogPost).where(BlogPost.slug == slug))
    post = result.scalars().first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    await db.delete(post)
    await db.commit()
    return {"message": "Post deleted"}


# ── Seed endpoint (admin) ──


@router.post("/seed")
async def seed_blog_posts(
    admin=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Seed the blog with starter articles. Skips duplicates."""
    from app.routers._blog_seed_data import SEED_POSTS

    created = 0
    skipped = 0
    for post_data in SEED_POSTS:
        existing = await db.execute(select(BlogPost).where(BlogPost.slug == post_data["slug"]))
        if existing.scalars().first():
            skipped += 1
            continue
        post = BlogPost(
            id=uuid4(),
            slug=post_data["slug"],
            title=post_data["title"],
            excerpt=post_data["excerpt"],
            content=post_data["content"],
            category=post_data["category"],
            tags=post_data.get("tags", []),
            meta_title=post_data.get("meta_title", post_data["title"][:200]),
            meta_description=post_data.get("meta_description", post_data["excerpt"][:500] if post_data.get("excerpt") else ""),
            author=post_data.get("author", f"{settings.PRODUCT_NAME} Team"),
            status="published",
            published_at=datetime.utcnow(),
        )
        db.add(post)
        created += 1

    await db.commit()
    return {"message": f"Seeded {created} posts, skipped {skipped} duplicates"}
