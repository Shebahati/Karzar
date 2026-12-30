"""Torob Product API v3 wire types (not storefront admin schemas)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class TorobProduct(BaseModel):
    page_unique: str = Field(max_length=200)
    page_url: str = Field(max_length=1500)
    title: str = Field(max_length=500)
    current_price: int = Field(ge=0)
    old_price: int | None = Field(default=None, ge=0)
    availability: bool
    category_name: str | None = Field(default=None, max_length=200)
    image_links: list[str] = Field(min_length=1)
    spec: dict[str, str | int]
    guarantee: str | None = Field(default=None, max_length=200)
    short_desc: str | None = Field(default=None, max_length=500)
    date_added: datetime
    date_updated: datetime


class TorobProductsResponse(BaseModel):
    api_version: Literal["torob_api_v3"] = "torob_api_v3"
    current_page: int | None = None
    total: int | None
    max_pages: int | None
    next_cursor: str | None = None
    products: list[TorobProduct]


class TorobError(BaseModel):
    error: str
