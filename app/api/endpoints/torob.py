"""Torob Product API v3: separately authenticated read-only product export."""

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.request_throttle import enforce_public_throttle
from app.db.database import get_db
from app.schemas.torob import TorobError, TorobProductsResponse
from app.services.torob.auth import AuthFailure, record_auth_rejection, verify_torob_token
from app.services.torob.contract import TorobRequestError, parse_request, public_origin
from app.services.torob.service import TorobCatalogDrift, list_products

router = APIRouter()
SORT = {"type": "string", "enum": ["date_added_desc", "date_updated_desc", "product_id_desc"]}


def _request_mode(properties: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


REQUEST_SCHEMA = {"oneOf": [
    _request_mode({"page_urls": {"type": "array", "minItems": 1, "maxItems": 1000, "items": {"type": "string", "maxLength": 1500}}}, ["page_urls"]),
    _request_mode({"page_uniques": {"type": "array", "minItems": 1, "maxItems": 1000, "items": {"type": "string", "maxLength": 200}}}, ["page_uniques"]),
    _request_mode({"page": {"type": "integer", "minimum": 1, "maximum": 100000}, "sort": SORT}, ["page", "sort"]),
    _request_mode({"sort": {"const": "product_id_desc"}, "cursor": {"type": "string"}}, ["sort"]),
]}


def _error(status: int, message: str, headers: dict | None = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": message}, headers=headers)


@router.post(
    "/products",
    response_model=TorobProductsResponse,
    summary="Torob Product API v3 (read-only)",
    openapi_extra={
        "parameters": [
            {"name": "X-Torob-Token", "in": "header", "required": True, "schema": {"type": "string"}},
            {"name": "X-Torob-Token-Version", "in": "header", "required": True, "schema": {"type": "string", "const": "1"}},
        ],
        "requestBody": {"required": True, "content": {"application/json": {"schema": REQUEST_SCHEMA}}},
    },
    responses={code: {"model": TorobError, "description": message} for code, message in (
        (400, "Invalid request"), (401, "Unauthorized"), (404, "Disabled"),
        (429, "Rate limited"), (503, "Temporarily unavailable"),
    )},
)
async def torob_products(request: Request, db: AsyncSession = Depends(get_db)):
    if not settings.TOROB_API_ENABLED:
        return _error(404, "not found")
    audience = settings.TOROB_API_AUDIENCE
    host = request.headers.getlist("host")
    tokens = request.headers.getlist("x-torob-token")
    versions = request.headers.getlist("x-torob-token-version")
    reason = None
    if len(host) != 1:
        reason = AuthFailure.HOST_COUNT
    elif host[0] != audience:
        reason = AuthFailure.HOST_MISMATCH
    elif len(tokens) != 1:
        reason = AuthFailure.TOKEN_HEADER_MISSING if not tokens else AuthFailure.TOKEN_HEADER_DUPLICATE
    elif len(versions) != 1:
        reason = AuthFailure.VERSION_HEADER_MISSING if not versions else AuthFailure.VERSION_HEADER_DUPLICATE
    if reason is not None:
        record_auth_rejection(reason)
        return _error(401, "unauthorized")
    if not verify_torob_token(tokens[0], versions[0], audience):
        return _error(401, "unauthorized")
    try:
        public_origin(settings.TOROB_PUBLIC_SITE_ORIGIN)
    except ValueError:
        return _error(503, "integration configuration unavailable")
    try:
        await enforce_public_throttle(
            request, scope="torob_products", max_requests=settings.PUBLIC_THROTTLE_TOROB_MAX,
            window_seconds=settings.PUBLIC_THROTTLE_TOROB_WINDOW,
        )
    except HTTPException as exc:
        if exc.status_code == 429:
            return _error(429, "rate limited", headers=exc.headers)
        raise
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        return _error(400, "application/json required")
    try:
        raw = await request.body()
        if len(raw) > settings.MAX_REQUEST_BODY_BYTES:
            return _error(400, "request too large")
        query = parse_request(raw)
    except TorobRequestError as exc:
        return _error(400, str(exc))
    try:
        return await list_products(db, query)
    except TorobCatalogDrift:
        return _error(503, "catalog changed; retry")
