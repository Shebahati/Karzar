"""Restricted CMS article drafts and technical asserted Knowledge Facts."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.core.errors import ErrorCode, api_error
from app.core.permissions import Permission
from app.db.database import get_db
from app.db.models.content import Article
from app.db.models.knowledge import KnowledgeFact, KnowledgePropertyDefinition
from app.db.models.user import User
from app.schemas.catalog_drafts import (
    ArticleBlock,
    CatalogArticleCreate,
    CatalogArticleDraft,
    CatalogArticlePage,
    CatalogArticlePatch,
    CatalogAssertedFact,
    CatalogFactCreate,
    CatalogFactPatch,
    CatalogTechnicalProperty,
)
from app.services import knowledge_fact_service as facts
from app.services.audit_service import record_audit
from app.services.catalog_content_service import get_content_product

router = APIRouter()
_blocks = TypeAdapter(list[ArticleBlock])
# Accepted SPEC-property-dictionary-system, technical examples and starter templates.
_technical_keys = frozenset({
    "measurement_range", "resolution", "accuracy", "material", "display_type",
    "data_output", "protection_rating", "standard_ref", "insert_shape",
    "insert_size", "grade", "coating", "chipbreaker", "application_material",
    "cutting_diameter", "shank_diameter", "flute_count", "overall_length",
})


def _article(row: Article) -> CatalogArticleDraft:
    try:
        blocks = _blocks.validate_python(row.blocks)
    except ValidationError:
        # Never pass arbitrary legacy JSON to the limited editor or erase it silently.
        blocks = None
    return CatalogArticleDraft(
        id=row.id, slug=row.slug, title=row.title, excerpt=row.excerpt,
        reading_minutes=row.reading_minutes, blocks=blocks, blocks_editable=blocks is not None,
    )


async def _draft_article(db: AsyncSession, article_id: int, *, lock: bool = False) -> Article:
    stmt = select(Article).where(Article.id == article_id)
    if lock:
        stmt = stmt.with_for_update()
    row = await db.scalar(stmt)
    if row is None or row.is_published:
        raise api_error(404, error_code=ErrorCode.NOT_FOUND, message="Article draft not found")
    return row


async def _finish_article(
    db: AsyncSession, row: Article, actor: User, action: str, fields: list[str]
) -> CatalogArticleDraft:
    await record_audit(
        db, actor_user_id=actor.id, action=action, entity_type="cms_article",
        entity_id=row.id, details={"fields": sorted(fields)},
    )
    await db.flush()
    result = _article(row)
    await db.commit()
    return result


@router.get("/articles", response_model=CatalogArticlePage)
async def list_catalog_article_drafts(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.CMS_READ)),
):
    predicate = Article.is_published.is_(False)
    total = await db.scalar(select(func.count(Article.id)).where(predicate))
    rows = await db.scalars(
        select(Article).where(predicate).order_by(Article.id).offset(skip).limit(limit)
    )
    return CatalogArticlePage(
        items=[_article(row) for row in rows], total=total or 0, skip=skip, limit=limit
    )


@router.get("/articles/{article_id}", response_model=CatalogArticleDraft)
async def read_catalog_article_draft(
    article_id: int,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.CMS_READ)),
):
    return _article(await _draft_article(db, article_id))


@router.post("/articles", response_model=CatalogArticleDraft, status_code=201)
async def create_catalog_article_draft(
    payload: CatalogArticleCreate,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.CMS_DRAFT_UPDATE)),
):
    data = payload.model_dump()
    row = Article(
        **data, is_published=False, published_at=datetime.now(UTC),
        author="تیم فنی کارزار", tags=[], related_product_ids=[],
    )
    db.add(row)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise api_error(409, error_code=ErrorCode.CONFLICT, message="Article slug already exists") from exc
    return await _finish_article(db, row, actor, "catalog_article_draft_create", list(data))


@router.patch("/articles/{article_id}", response_model=CatalogArticleDraft)
async def patch_catalog_article_draft(
    article_id: int,
    payload: CatalogArticlePatch,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.CMS_DRAFT_UPDATE)),
):
    row = await _draft_article(db, article_id, lock=True)
    changes = payload.model_dump(exclude_unset=True)
    if "blocks" in changes and not _article(row).blocks_editable:
        raise api_error(409, error_code=ErrorCode.CONFLICT, message="Legacy article blocks require admin review")
    for field in ("title", "excerpt", "reading_minutes", "blocks"):
        if field in changes:
            setattr(row, field, changes[field])
    return await _finish_article(db, row, actor, "catalog_article_draft_update", list(changes))


def _technical_definitions():
    return select(KnowledgePropertyDefinition).where(
        KnowledgePropertyDefinition.key.in_(_technical_keys),
        KnowledgePropertyDefinition.status == "active",
        KnowledgePropertyDefinition.customer_facing.is_(True),
    )


async def _require_technical_definition(db: AsyncSession, definition_id: str) -> None:
    if await db.scalar(
        _technical_definitions().where(KnowledgePropertyDefinition.definition_id == definition_id)
    ) is None:
        raise api_error(404, error_code=ErrorCode.NOT_FOUND, message="Technical definition not available")


@router.get("/technical-properties", response_model=list[CatalogTechnicalProperty])
async def list_catalog_technical_properties(
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.KNOWLEDGE_READ)),
):
    rows = await db.scalars(_technical_definitions().order_by(KnowledgePropertyDefinition.key))
    return [
        CatalogTechnicalProperty(
            definition_id=row.definition_id, key=row.key, label_fa=row.label_fa,
            label_en=row.label_en, data_type=row.data_type, default_unit=row.default_unit,
        )
        for row in rows
    ]


def _fact(row: KnowledgeFact) -> CatalogAssertedFact:
    return CatalogAssertedFact(
        id=row.id, product_id=row.entity_id, definition_id=row.definition_id,
        value=row.value, unit=row.unit, qualifier=row.qualifier, confidence=row.confidence,
    )


@router.get("/products/{product_id}/asserted-facts", response_model=list[CatalogAssertedFact])
async def list_catalog_asserted_facts(
    product_id: int,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.KNOWLEDGE_READ)),
):
    await get_content_product(db, product_id)
    definitions = await db.scalars(_technical_definitions())
    allowed = {row.definition_id for row in definitions}
    rows = await db.scalars(
        select(KnowledgeFact).where(
            KnowledgeFact.entity_id == product_id, KnowledgeFact.status == "asserted",
            KnowledgeFact.definition_id.in_(allowed),
        ).order_by(KnowledgeFact.id)
    )
    result = []
    for row in rows:
        try:
            result.append(_fact(row))
        except ValidationError:
            continue
    return result


@router.post(
    "/products/{product_id}/asserted-facts", response_model=CatalogAssertedFact, status_code=201
)
async def create_catalog_asserted_fact(
    product_id: int,
    payload: CatalogFactCreate,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.KNOWLEDGE_DRAFT_UPDATE)),
):
    await get_content_product(db, product_id, lock=True)
    await _require_technical_definition(db, payload.definition_id)
    row = await facts.create_fact(db, product_id=product_id, actor=actor, **payload.model_dump())
    result = _fact(row)
    await db.commit()
    return result


@router.patch("/asserted-facts/{fact_id}", response_model=CatalogAssertedFact)
async def patch_catalog_asserted_fact(
    fact_id: int,
    payload: CatalogFactPatch,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.KNOWLEDGE_DRAFT_UPDATE)),
):
    # The canonical service takes the same lock again in this transaction;
    # all lifecycle writers use this lock as well.
    row = await facts.get_fact_for_update(db, fact_id)
    if row.status != "asserted":
        raise api_error(404, error_code=ErrorCode.NOT_FOUND, message="Asserted Fact not found")
    await get_content_product(db, row.entity_id)
    await _require_technical_definition(db, row.definition_id)
    try:
        _fact(row)
    except ValidationError as exc:
        raise api_error(409, error_code=ErrorCode.CONFLICT, message="Legacy Fact requires admin review") from exc
    row = await facts.update_fact(
        db, fact_id=fact_id, patch=payload.model_dump(exclude_unset=True),
        actor=actor, change_reason="catalog asserted Fact edit",
    )
    result = _fact(row)
    await db.commit()
    return result
