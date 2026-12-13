"""Order endpoints: admin management, customer history, and public tracking."""

from datetime import UTC, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, Query, Request, status
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_storefront_user,
    get_current_super_admin,
    get_current_super_admin_with_step_up,
)
from app.core.config import settings
from app.core.errors import ErrorCode, api_error
from app.core.request_throttle import enforce_public_throttle
from app.core.security import verify_step_up_token
from app.crud import commerce as crud_commerce
from app.crud import platform as crud_platform
from app.db.database import get_db
from app.db.models.commerce import Order, OrderMode, OrderStatus, PaymentStatus
from app.db.models.user import User
from app.schemas.common import build_pagination_meta, resolve_pagination
from app.schemas.order import (
    AcquisitionReportResponse,
    AcquisitionReportRow,
    IssueQuoteRequest,
    OrderAcquisitionDetail,
    OrderDetailResponse,
    OrderItemResponse,
    OrderListResponse,
    OrderStatusUpdateRequest,
    OrderSummary,
    OrderTrackingEvent,
    OrderTrackingItemResponse,
    OrderTrackingResponse,
)
from app.services.audit_service import record_audit
from app.services.logistics.customer_shipping_display import customer_shipping_labels
from app.services.logistics.exceptions import ShipmentStateError
from app.services.logistics.manual_portal_guard import lock_order_for_status_update
from app.services.logistics.service import admin_shipment_view, public_shipment_view
from app.services.order_attribution import report_row_key, source_label_fa
from app.services.order_service import (
    ManualPortalOrderBypassError,
    allowed_next_statuses,
    build_invoice_response,
    issue_order_quote,
    payment_status_label,
    status_label,
    transition_order_status,
)
from app.utils.storefront_catalog import decimal_to_api_string

router = APIRouter()

_VALID_ORDER_SORTS = frozenset({"newest", "oldest", "total_asc", "total_desc"})
_SENSITIVE_STATUSES = frozenset({OrderStatus.CANCELLED.value})


def _build_timeline(order: Order) -> list[OrderTrackingEvent]:
    events = list(order.status_events or [])
    if not events:
        return [
            OrderTrackingEvent(
                status=order.status,
                status_label=status_label(order.status),
                occurred_at=order.updated_at or order.created_at,
                description=None,
                actor="system",
            )
        ]
    return [
        OrderTrackingEvent(
            status=event.status,
            status_label=status_label(event.status),
            occurred_at=event.created_at,
            description=event.description,
            actor=event.actor,
        )
        for event in events
    ]


def _acquisition_detail(order: Order) -> OrderAcquisitionDetail:
    src = order.acquisition_source or "unknown"
    first = order.acquisition_first_touch_source or src
    last_nd = order.acquisition_last_non_direct_source
    return OrderAcquisitionDetail(
        source=src,
        source_label=source_label_fa(src),
        first_touch_source=first,
        first_touch_source_label=source_label_fa(first),
        last_non_direct_source=last_nd,
        last_non_direct_source_label=source_label_fa(last_nd) if last_nd else None,
        source_subtype=order.acquisition_source_subtype,
        method=order.acquisition_method,
        landing_path=order.acquisition_landing_path,
        captured_at=order.acquisition_captured_at,
        campaign=order.acquisition_campaign,
    )


def _to_summary(order: Order) -> OrderSummary:
    src = order.acquisition_source or "unknown"
    return OrderSummary(
        id=order.id,
        tracking_code=order.tracking_code,
        mode=order.mode.value if isinstance(order.mode, OrderMode) else str(order.mode),
        status=order.status,
        status_label=status_label(order.status),
        payment_status=order.payment_status,
        payment_status_label=payment_status_label(order.payment_status),
        estimated_total=decimal_to_api_string(order.estimated_total),
        customer_full_name=order.customer_full_name,
        customer_phone=order.customer_phone,
        company_name=order.company_name,
        created_at=order.created_at,
        updated_at=order.updated_at,
        acquisition_source=src,
        acquisition_source_label=source_label_fa(src),
    )


def _to_detail(order: Order) -> OrderDetailResponse:
    summary = _to_summary(order)
    return OrderDetailResponse(
        **summary.model_dump(),
        customer_is_guest=order.customer_is_guest,
        note=order.note,
        admin_note=order.admin_note,
        shipping=order.shipping,
        user_id=order.user_id,
        postal_tracking_code=order.postal_tracking_code,
        delivery_eta=order.delivery_eta,
        shipping_provider=order.shipping_provider,
        shipping_payment_mode=order.shipping_payment_mode,
        shipping_customer_cost=decimal_to_api_string(order.shipping_customer_cost),
        shipping_provider_quoted_cost=decimal_to_api_string(order.shipping_provider_quoted_cost),
        shipping_carrier_code=order.shipping_carrier_code,
        shipping_service_code=order.shipping_service_code,
        shipments=[admin_shipment_view(shipment) for shipment in (order.shipments or [])],
        invoice=build_invoice_response(order.invoice),
        items=[
            OrderItemResponse(
                id=item.id,
                product_id=item.product_id,
                quantity=item.quantity,
                unit_price=decimal_to_api_string(item.unit_price),
                product_name=item.product_name,
                product_sku=item.product_sku,
                tax_percent=decimal_to_api_string(item.tax_percent) or "0",
            )
            for item in order.items
        ],
        allowed_next_statuses=allowed_next_statuses(order.status),
        timeline=_build_timeline(order),
        acquisition=_acquisition_detail(order),
    )


@router.get(
    "/me", response_model=OrderListResponse, summary="List the authenticated customer's orders"
)
async def list_my_orders(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_storefront_user),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
):
    orders, total = await crud_commerce.list_orders(
        db, skip=skip, limit=limit, user_id=current_user.id
    )
    return {
        "data": [_to_summary(order) for order in orders],
        "meta": build_pagination_meta(total_count=total, skip=skip, limit=limit),
    }




@router.get(
    "/reports/acquisition",
    response_model=AcquisitionReportResponse,
    summary="Acquisition channel report (admin)",
)
async def acquisition_report(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_super_admin),
    from_date: datetime | None = Query(None),
    to_date: datetime | None = Query(None),
):
    filters = [Order.deleted_at.is_(None), Order.mode == OrderMode.PURCHASE]
    if from_date is not None:
        filters.append(Order.created_at >= from_date)
    if to_date is not None:
        filters.append(Order.created_at <= to_date)

    stmt = (
        select(
            Order.acquisition_source,
            Order.acquisition_source_subtype,
            func.count(Order.id),
            func.sum(
                case((Order.payment_status == PaymentStatus.PAID.value, 1), else_=0)
            ),
        )
        .where(*filters)
        .group_by(Order.acquisition_source, Order.acquisition_source_subtype)
    )
    rows_raw = (await db.execute(stmt)).all()
    paid_sales_stmt = (
        select(
            Order.acquisition_source,
            Order.acquisition_source_subtype,
            func.coalesce(func.sum(Order.estimated_total), 0),
        )
        .where(*filters, Order.payment_status == PaymentStatus.PAID.value)
        .group_by(Order.acquisition_source, Order.acquisition_source_subtype)
    )
    sales_by_key = {
        report_row_key(row[0], row[1]): row[2]
        for row in (await db.execute(paid_sales_stmt)).all()
    }
    rows: list[AcquisitionReportRow] = []
    for source, subtype, total_count, paid_count in rows_raw:
        key = report_row_key(source, subtype)
        sales = sales_by_key.get(key, Decimal("0"))
        rows.append(
            AcquisitionReportRow(
                source=key,
                source_label=source_label_fa(source, subtype),
                order_count=int(total_count),
                paid_order_count=int(paid_count or 0),
                paid_sales_toman=decimal_to_api_string(sales) or "0",
            )
        )
    rows.sort(key=lambda r: r.paid_order_count, reverse=True)
    return AcquisitionReportResponse(from_date=from_date, to_date=to_date, rows=rows)

@router.get(
    "/track/{tracking_code}",
    response_model=OrderTrackingResponse,
    summary="Public order tracking by code",
)
async def track_order(tracking_code: str, request: Request, db: AsyncSession = Depends(get_db)):
    await enforce_public_throttle(
        request,
        scope="tracking",
        max_requests=settings.PUBLIC_THROTTLE_TRACKING_MAX,
        window_seconds=settings.PUBLIC_THROTTLE_TRACKING_WINDOW,
    )
    order = await crud_commerce.get_order_by_tracking_code(db, tracking_code.strip())
    if not order:
        raise api_error(
            status.HTTP_404_NOT_FOUND,
            error_code=ErrorCode.NOT_FOUND,
            message=f"Order '{tracking_code}' not found",
        )
    method_label, cost_label = customer_shipping_labels(
        shipping=order.shipping,
        shipping_provider=order.shipping_provider,
        shipping_service_code=order.shipping_service_code,
        shipping_payment_mode=order.shipping_payment_mode,
    )
    tracking_display = order.postal_tracking_code
    if not tracking_display and order.shipments:
        for shipment in order.shipments:
            if shipment.tracking_code:
                tracking_display = shipment.tracking_code
                break
    return OrderTrackingResponse(
        tracking_code=order.tracking_code,
        mode=order.mode.value if isinstance(order.mode, OrderMode) else str(order.mode),
        status=order.status,
        status_label=status_label(order.status),
        created_at=order.created_at,
        shipping_payment_mode=order.shipping_payment_mode,
        shipping_method_label=method_label,
        shipping_cost_label=cost_label,
        postal_tracking_code=tracking_display,
        items=[
            OrderTrackingItemResponse(
                product_id=item.product_id,
                quantity=item.quantity,
                unit_price=decimal_to_api_string(item.unit_price),
                product_name=item.product_name,
                product_sku=item.product_sku,
            )
            for item in order.items
        ],
        timeline=_build_timeline(order),
        shipments=[public_shipment_view(shipment) for shipment in (order.shipments or [])],
    )


@router.get("", response_model=OrderListResponse, summary="List orders (admin)")
async def list_orders(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_super_admin),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    page: int | None = Query(None, ge=1),
    page_size: int | None = Query(None, ge=1, le=200),
    status_filter: str | None = Query(None, alias="status"),
    mode: str | None = Query(None),
    payment_status: str | None = Query(None),
    phone: str | None = Query(None),
    customer_phone: str | None = Query(None),
    search: str | None = Query(None),
    sort: str = Query("newest"),
    acquisition_source: str | None = Query(None, alias="acquisition_source"),
    open: bool | None = Query(
        None, description="Filter to actionable open orders for the given mode"
    ),
):
    if sort not in _VALID_ORDER_SORTS:
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            error_code=ErrorCode.VALIDATION_FAILED,
            message="Invalid sort key",
            details=[
                {
                    "field": "sort",
                    "message": f"must be one of: {', '.join(sorted(_VALID_ORDER_SORTS))}",
                }
            ],
        )

    resolved_skip, resolved_limit = resolve_pagination(
        page=page, page_size=page_size, skip=skip, limit=limit
    )

    if status_filter is not None:
        try:
            status_filter = OrderStatus(status_filter).value
        except ValueError:
            raise api_error(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                error_code=ErrorCode.VALIDATION_FAILED,
                message="Invalid status filter",
                details=[{"field": "status", "message": "unknown status code"}],
            ) from None

    mode_enum: OrderMode | None = None
    if mode is not None:
        try:
            mode_enum = OrderMode(mode)
        except ValueError:
            raise api_error(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                error_code=ErrorCode.VALIDATION_FAILED,
                message="Invalid mode filter",
                details=[{"field": "mode", "message": "must be 'purchase' or 'inquiry'"}],
            ) from None

    orders, total = await crud_commerce.list_orders(
        db,
        skip=resolved_skip,
        limit=resolved_limit,
        status=status_filter,
        mode=mode_enum,
        payment_status=payment_status,
        phone=phone,
        customer_phone=customer_phone,
        search=search,
        sort=sort,
        open_only=open,
        acquisition_source=acquisition_source,
    )
    return {
        "data": [_to_summary(order) for order in orders],
        "meta": build_pagination_meta(total_count=total, skip=resolved_skip, limit=resolved_limit),
    }


@router.get("/{order_id}", response_model=OrderDetailResponse, summary="Get order detail (admin)")
async def get_order(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_super_admin),
):
    order = await crud_commerce.get_order_by_id(db, order_id)
    if not order:
        raise api_error(
            status.HTTP_404_NOT_FOUND,
            error_code=ErrorCode.NOT_FOUND,
            message=f"Order '{order_id}' not found",
        )
    return _to_detail(order)


@router.patch(
    "/{order_id}/status", response_model=OrderDetailResponse, summary="Update order status (admin)"
)
async def update_order_status(
    order_id: int,
    payload: OrderStatusUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_super_admin),
    x_step_up_token: str | None = Header(None, alias="X-Step-Up-Token"),
):
    order = await lock_order_for_status_update(db, order_id)
    if order is None:
        raise api_error(
            status.HTTP_404_NOT_FOUND,
            error_code=ErrorCode.NOT_FOUND,
            message=f"Order '{order_id}' not found",
        )

    if payload.status in _SENSITIVE_STATUSES:
        if not x_step_up_token:
            raise api_error(
                status.HTTP_403_FORBIDDEN,
                error_code=ErrorCode.STEP_UP_REQUIRED,
                message="Step-up authentication required to cancel an order",
            )
        step_up_payload = verify_step_up_token(x_step_up_token)
        if step_up_payload.get("sub") != current_user.phone_number:
            raise api_error(
                status.HTTP_403_FORBIDDEN,
                error_code=ErrorCode.STEP_UP_MISMATCH,
                message="Step-up token does not match the authenticated user",
            )
        consumed = await crud_platform.consume_step_up_jti(
            db,
            jti=step_up_payload["jti"],
            expires_at=datetime.fromtimestamp(step_up_payload["exp"], tz=UTC),
        )
        if not consumed:
            raise api_error(
                status.HTTP_403_FORBIDDEN,
                error_code=ErrorCode.STEP_UP_INVALID,
                message="Step-up token has already been used",
            )

    try:
        await transition_order_status(
            db,
            order,
            payload.status,
            note=payload.note,
            postal_tracking_code=payload.postal_tracking_code,
            delivery_eta=payload.delivery_eta,
            actor="admin",
        )
    except ShipmentStateError as exc:
        raise api_error(
            status.HTTP_409_CONFLICT,
            error_code=ErrorCode.SHIPMENT_STATE_INVALID,
            message=str(exc),
            details=[{"field": "status", "message": str(exc)}],
        ) from exc
    except ManualPortalOrderBypassError as exc:
        raise api_error(
            status.HTTP_409_CONFLICT,
            error_code=ErrorCode.SHIPMENT_STATE_INVALID,
            message=str(exc),
            details=[{"field": "status", "message": str(exc)}],
        ) from exc
    except ValueError as exc:
        raise api_error(
            status.HTTP_409_CONFLICT,
            error_code=ErrorCode.CONFLICT,
            message=str(exc),
            details=[{"field": "status", "message": str(exc)}],
        ) from exc

    await db.commit()
    if payload.status in _SENSITIVE_STATUSES:
        await record_audit(
            db,
            actor_user_id=current_user.id,
            action="status_change",
            entity_type="order",
            entity_id=order.id,
            details={"to": payload.status},
        )
        await db.commit()
    refreshed = await crud_commerce.get_order_by_id(db, order_id)
    return _to_detail(refreshed)


@router.post(
    "/{order_id}/quote", response_model=OrderDetailResponse, summary="Issue inquiry quote (admin)"
)
async def issue_quote(
    order_id: int,
    payload: IssueQuoteRequest,
    db: AsyncSession = Depends(get_db),
    admin_user: User = Depends(get_current_super_admin),
):
    order = await crud_commerce.get_order_by_id(db, order_id)
    if not order:
        raise api_error(
            status.HTTP_404_NOT_FOUND,
            error_code=ErrorCode.NOT_FOUND,
            message=f"Order '{order_id}' not found",
        )
    try:
        await issue_order_quote(db, order, payload)
    except ValueError as exc:
        raise api_error(
            status.HTTP_400_BAD_REQUEST,
            error_code=ErrorCode.VALIDATION_FAILED,
            message=str(exc),
            details=[{"field": "items", "message": str(exc)}],
        ) from exc

    await db.commit()
    await record_audit(
        db,
        actor_user_id=admin_user.id,
        action="issue_quote",
        entity_type="order",
        entity_id=order.id,
        details={"mode": "line_items"},
    )
    await db.commit()
    refreshed = await crud_commerce.get_order_by_id(db, order_id)
    return _to_detail(refreshed)


@router.delete(
    "/{order_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Archive order (soft delete, admin)",
)
async def archive_order(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    admin_user: User = Depends(get_current_super_admin_with_step_up),
):
    from datetime import datetime

    order = await crud_commerce.get_order_by_id(db, order_id)
    if not order:
        raise api_error(
            status.HTTP_404_NOT_FOUND,
            error_code=ErrorCode.NOT_FOUND,
            message=f"Order '{order_id}' not found",
        )
    order.deleted_at = datetime.now(UTC)
    await record_audit(
        db,
        actor_user_id=admin_user.id,
        action="soft_delete",
        entity_type="order",
        entity_id=order.id,
        details={"tracking_code": order.tracking_code},
    )
    await db.commit()
