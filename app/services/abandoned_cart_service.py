"""Admin abandoned-cart queries."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models.platform import Cart, CartItem, CartLane
from app.db.models.product import Product
from app.db.models.user import User
from app.utils.public_catalog import get_first_valid_public_image_url

GUEST_DISPLAY_NAME = "مهمان ناشناس"


def _non_empty_purchase_cart_filters(*, cutoff: datetime) -> list:
    has_line = exists(
        select(1).where(
            CartItem.cart_id == Cart.id,
            CartItem.quantity > 0,
        )
    )
    owner_present = or_(
        Cart.user_id.isnot(None),
        Cart.guest_token.isnot(None),
    )
    return [
        Cart.lane == CartLane.PURCHASE,
        Cart.updated_at <= cutoff,
        has_line,
        owner_present,
    ]


def _item_row(
    item: CartItem,
    product: Product | None,
) -> dict:
    is_missing = product is None or product.deleted_at is not None
    has_price = (
        product is not None
        and product.base_price is not None
        and not is_missing
        and product.is_active
        and product.is_available
    )
    unit = Decimal(str(product.base_price)) if has_price else None
    line_total = (unit * item.quantity) if unit is not None else None
    return {
        "product_id": item.product_id,
        "quantity": item.quantity,
        "product_name": product.name if product else None,
        "product_sku": product.sku if product else None,
        "manufacturer_code": product.manufacturer_code if product else None,
        "unit_price_estimate": unit,
        "line_total_estimate": line_total,
        "is_available": bool(has_price),
        "is_missing_product": is_missing,
        "thumbnail_url": get_first_valid_public_image_url(product) if product else None,
    }


def _estimate_cart_value(item_rows: list[dict]) -> tuple[Decimal, bool]:
    """Return (partial_sum, value_is_complete). Incomplete when any line lacks a price."""
    total = Decimal("0")
    complete = True
    for row in item_rows:
        if row["quantity"] <= 0:
            continue
        line = row.get("line_total_estimate")
        if line is not None:
            total += line
        else:
            complete = False
    return total, complete


async def list_abandoned_carts(
    db: AsyncSession,
    *,
    skip: int = 0,
    limit: int = 50,
    inactive_hours: int = 24,
) -> tuple[list[dict], int]:
    """Non-empty purchase carts inactive ≥ inactive_hours (users + guests; no lifetime paid-order exclusion)."""
    cutoff = datetime.now(UTC) - timedelta(hours=inactive_hours)
    filters = _non_empty_purchase_cart_filters(cutoff=cutoff)

    count_stmt = select(func.count()).select_from(Cart).where(*filters)
    total = int((await db.execute(count_stmt)).scalar_one() or 0)

    stmt = (
        select(Cart)
        .where(*filters)
        .options(selectinload(Cart.items))
        .order_by(Cart.updated_at.desc(), Cart.id.desc())
        .offset(skip)
        .limit(limit)
    )
    carts = list((await db.execute(stmt)).scalars().all())
    if not carts:
        return [], total

    user_ids = [cart.user_id for cart in carts if cart.user_id is not None]
    users_by_id: dict[int, User] = {}
    if user_ids:
        user_rows = await db.execute(select(User).where(User.id.in_(user_ids)))
        users_by_id = {user.id: user for user in user_rows.scalars().all()}

    product_ids = {
        item.product_id for cart in carts for item in cart.items if item.quantity > 0
    }
    products_by_id: dict[int, Product] = {}
    if product_ids:
        product_rows = await db.execute(
            select(Product)
            .where(Product.id.in_(product_ids))
            .options(selectinload(Product.images))
        )
        products_by_id = {product.id: product for product in product_rows.scalars().all()}

    rows: list[dict] = []
    for cart in carts:
        line_items = [item for item in cart.items if item.quantity > 0]
        if not line_items:
            continue
        is_guest = cart.user_id is None
        user = users_by_id.get(cart.user_id) if cart.user_id else None
        item_payloads = [
            _item_row(item, products_by_id.get(item.product_id)) for item in line_items
        ]
        product_line_count = len(item_payloads)
        item_count = sum(item.quantity for item in line_items)
        cart_value, cart_value_is_complete = _estimate_cart_value(item_payloads)
        if is_guest:
            customer_name = GUEST_DISPLAY_NAME
            customer_phone = None
        else:
            customer_name = (user.full_name if user and user.full_name else None) or "—"
            customer_phone = user.phone_number if user else None

        rows.append(
            {
                "cart_id": cart.id,
                "user_id": cart.user_id,
                "is_guest": is_guest,
                "customer_name": customer_name,
                "customer_phone": customer_phone,
                "product_line_count": product_line_count,
                "item_count": item_count,
                "cart_value": cart_value,
                "cart_value_is_estimate": True,
                "cart_value_is_complete": cart_value_is_complete,
                "last_activity_at": cart.updated_at,
                "items": item_payloads,
            }
        )
    return rows, total
