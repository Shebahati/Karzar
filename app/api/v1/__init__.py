"""API v1 router aggregating all endpoint modules."""

from fastapi import APIRouter

from app.api.endpoints import (
    abandoned_carts,
    auth,
    brand,
    brand_bulk_pricing,
    cart,
    catalog_content,
    catalog_drafts,
    catalog_media,
    category,
    cms,
    emalls,
    hero_design,
    hesabfa,
    home_merchandising,
    knowledge,
    knowledge_batch,
    knowledge_evidence,
    knowledge_facts,
    knowledge_taxonomy,
    knowledge_wave_runs,
    knowledge_waves,
    order,
    payment,
    product,
    product_type_definitions,
    product_types,
    shipping,
    storefront,
    torob,
    users,
)

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(product.router, prefix="/products", tags=["Products"])
api_router.include_router(
    catalog_content.router, prefix="/admin/catalog-content", tags=["Admin — Catalog Content"]
)
api_router.include_router(
    catalog_media.router, prefix="/admin/catalog-content", tags=["Admin — Catalog Content"]
)
api_router.include_router(
    catalog_drafts.router, prefix="/admin/catalog-content", tags=["Admin — Catalog Content"]
)
api_router.include_router(category.router, prefix="/categories", tags=["Categories"])
api_router.include_router(brand.router, prefix="/brands", tags=["Brands"])
api_router.include_router(
    brand_bulk_pricing.router,
    prefix="/admin/brand-bulk-pricing",
    tags=["Admin — Brand Bulk Pricing"],
)
api_router.include_router(cart.router, prefix="/cart", tags=["Cart"])
api_router.include_router(order.router, prefix="/orders", tags=["Orders"])
api_router.include_router(
    abandoned_carts.router, prefix="/abandoned-carts", tags=["Abandoned Carts"]
)
api_router.include_router(payment.router, prefix="/payments", tags=["Payments"])
api_router.include_router(users.router, prefix="/users", tags=["Users"])
api_router.include_router(cms.router, prefix="/cms", tags=["CMS"])
api_router.include_router(hero_design.cms_router, prefix="/cms", tags=["CMS"])
api_router.include_router(home_merchandising.router, prefix="/home-merchandising", tags=["Home Merchandising"])
api_router.include_router(knowledge.router, prefix="/knowledge", tags=["Knowledge"])
api_router.include_router(
    product_types.router,
    prefix="/knowledge",
    tags=["Knowledge"],
)
api_router.include_router(
    product_type_definitions.router,
    prefix="/knowledge",
    tags=["Knowledge"],
)
api_router.include_router(
    knowledge_facts.router,
    prefix="/knowledge",
    tags=["Knowledge"],
)
api_router.include_router(
    knowledge_batch.router,
    prefix="/knowledge",
    tags=["Knowledge"],
)
api_router.include_router(
    knowledge_evidence.router,
    prefix="/knowledge",
    tags=["Knowledge"],
)
api_router.include_router(
    knowledge_taxonomy.router,
    prefix="/knowledge",
    tags=["Knowledge"],
)
api_router.include_router(
    knowledge_waves.router,
    prefix="/knowledge",
    tags=["Knowledge"],
)
api_router.include_router(
    knowledge_wave_runs.router,
    prefix="/knowledge",
    tags=["Knowledge"],
)
api_router.include_router(hesabfa.router, prefix="/hesabfa", tags=["Hesabfa"])
api_router.include_router(
    emalls.router,
    prefix="/integrations/emalls",
    tags=["Integrations — Emalls"],
)
api_router.include_router(
    torob.router,
    prefix="/integrations/torob",
    tags=["Integrations — Torob"],
)
api_router.include_router(storefront.router, tags=["Storefront"])
api_router.include_router(shipping.router, tags=["Shipping"])
