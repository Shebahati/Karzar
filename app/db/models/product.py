"""Catalog ORM models: categories, brands, products, and product images."""

import enum
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from app.db.models.content import ProductComment
    from app.db.models.product_type import ProductType

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base


def _enum_values(enum_cls: type[enum.Enum]) -> list[str]:
    """Persist enum member values (lowercase strings) instead of Python names."""
    return [member.value for member in enum_cls]


class StockUnitEnum(str, enum.Enum):
    PIECE = "piece"
    KG = "kg"
    METER = "meter"
    PACK = "pack"


class StockMovementType(str, enum.Enum):
    SALE = "sale"
    RETURN = "return"
    ADJUSTMENT = "adjustment"


def get_default_specifications() -> dict[str, Any]:
    """Factory for the JSONB specifications column default structure."""
    return {
        "technical_specs": {
            "range": "",
            "accuracy": "",
            "resolution": "",
            "material": "",
            "standard": "",
            "battery_type": "",
        },
        "features": {
            "waterproof": False,
            "data_output": False,
            "auto_power_off": False,
            "buttons": [],
            "certification": "",
        },
        "dimensions": {"L_mm": 0.0, "a_mm": 0.0, "b_mm": 0.0, "c_mm": 0.0, "d_mm": 0.0},
        "optional_accessories": [],
    }


class Category(Base):
    """Self-referential category tree node."""

    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint(
            "parent_id",
            "name",
            name="uq_categories_parent_name",
            postgresql_nulls_not_distinct=True,
        ),
        Index("ix_categories_parent_id", "parent_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(200), unique=True, index=True, nullable=False)
    meta_title: Mapped[str | None] = mapped_column(String(255))
    meta_description: Mapped[str | None] = mapped_column(String(500))
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    spec_template_key: Mapped[str | None] = mapped_column(String(50), nullable=True)
    icon: Mapped[str | None] = mapped_column(String(50), nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Storefront megamenu presentation (admin-editable).
    megamenu_hidden: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    megamenu_as_leaf: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    # None = auto (branch headers bold; terminal links normal). True/False override.
    megamenu_bold: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # Local Hesabfa category reference (metadata only while sync disabled).
    hesabfa_category_code: Mapped[str | None] = mapped_column(String(64), nullable=True)

    subcategories: Mapped[list["Category"]] = relationship("Category", back_populates="parent")
    parent: Mapped[Optional["Category"]] = relationship(
        "Category", back_populates="subcategories", remote_side=[id]
    )
    products: Mapped[list["Product"]] = relationship("Product", back_populates="category")

    def __str__(self) -> str:
        return self.name


class Brand(Base):
    __tablename__ = "brands"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(200), unique=True, index=True, nullable=False)
    meta_title: Mapped[str | None] = mapped_column(String(255))
    meta_description: Mapped[str | None] = mapped_column(String(500))
    country: Mapped[str | None] = mapped_column(String(50))
    logo_url: Mapped[str | None] = mapped_column(String(500))
    products: Mapped[list["Product"]] = relationship("Product", back_populates="brand")

    def __str__(self) -> str:
        return self.name


class Product(Base):
    """Core product entity with monetary fields stored as Numeric/Decimal."""

    __tablename__ = "products"
    __table_args__ = (
        Index("ix_products_category_id", "category_id"),
        Index("ix_products_brand_id", "brand_id"),
        Index("ix_products_product_type_id", "product_type_id"),
        Index("ix_products_active_list", "is_active", "deleted_at"),
        CheckConstraint("stock_quantity >= 0", name="ck_products_stock_non_negative"),
        CheckConstraint(
            "package_length_cm IS NULL OR package_length_cm > 0",
            name="ck_products_package_length_positive",
        ),
        CheckConstraint(
            "package_width_cm IS NULL OR package_width_cm > 0",
            name="ck_products_package_width_positive",
        ),
        CheckConstraint(
            "package_height_cm IS NULL OR package_height_cm > 0",
            name="ck_products_package_height_positive",
        ),
        CheckConstraint(
            "shipping_class IS NULL OR shipping_class IN ('parcel', 'freight_only')",
            name="ck_products_shipping_class",
        ),
        Index(
            "uq_products_sku_active",
            "sku",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "ix_products_specifications_gin",
            "specifications",
            postgresql_using="gin",
        ),
        # Phase 2A: non-unique OEM identity indexes (no UNIQUE — known collisions).
        Index("ix_products_manufacturer_code", "manufacturer_code"),
        Index(
            "ix_products_brand_id_manufacturer_code",
            "brand_id",
            "manufacturer_code",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sku: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    meta_title: Mapped[str | None] = mapped_column(String(255))
    meta_description: Mapped[str | None] = mapped_column(String(500))
    name: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    # Phase 2A: verified canonical OEM identity only. Null = unset, never a guess.
    # Candidates must not populate this column (see PHASE-2A-MANUFACTURER-IDENTITY.md).
    manufacturer_code: Mapped[str | None] = mapped_column(String(255), nullable=True)

    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), nullable=False)
    brand_id: Mapped[int | None] = mapped_column(ForeignKey("brands.id"))
    # ADR-015 Hybrid PT-W1: nullable primary engineering classification (RESTRICT delete).
    product_type_id: Mapped[int | None] = mapped_column(ForeignKey("product_types.id"))

    base_price: Mapped[Decimal | None] = mapped_column(Numeric(15, 2))
    # Deprecated for sellable UX: warehouse counts live in Hesabfa only.
    stock_quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.0"), server_default="0"
    )
    is_available: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )
    hesabfa_category_override_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    stock_unit: Mapped[StockUnitEnum] = mapped_column(
        Enum(StockUnitEnum, values_callable=_enum_values, name="stockunitenum", native_enum=True),
        default=StockUnitEnum.PIECE,
        server_default="piece",
    )

    warranty_text: Mapped[str | None] = mapped_column(String(255))
    weight_grams: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    # Packaged-parcel dimensions for logistics. Null = unknown, never treat as zero.
    # Do not read specifications.dimensions (engineering) for shipping.
    package_length_cm: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    package_width_cm: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    package_height_cm: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    # NULL = UNKNOWN / not reviewed. Do not default to false or "parcel".
    shipping_is_fragile: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    shipping_is_liquid: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    shipping_class: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_original: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    tax_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("0.0"), server_default="0"
    )

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    pdf_catalog_url: Mapped[str | None] = mapped_column(String(500))
    short_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    original_price: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), nullable=True)
    specifications: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=get_default_specifications
    )

    category: Mapped[Optional["Category"]] = relationship("Category", back_populates="products")
    brand: Mapped[Optional["Brand"]] = relationship("Brand", back_populates="products")
    product_type: Mapped[Optional["ProductType"]] = relationship(
        "ProductType", back_populates="products"
    )
    images: Mapped[list["ProductImage"]] = relationship(
        "ProductImage", back_populates="product", cascade="all, delete-orphan"
    )
    comments: Mapped[list["ProductComment"]] = relationship(
        "ProductComment", back_populates="product", cascade="all, delete-orphan"
    )
    stock_movements: Mapped[list["StockMovement"]] = relationship(
        "StockMovement", back_populates="product", cascade="all, delete-orphan"
    )


class StockMovement(Base):
    """Append-only inventory movement audit ledger."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        Index("ix_stock_movements_product_id", "product_id"),
        Index("ix_stock_movements_reference_id", "reference_id"),
        Index("ix_stock_movements_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False
    )
    quantity_change: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    movement_type: Mapped[str] = mapped_column(String(20), nullable=False)
    reference_id: Mapped[str] = mapped_column(String(64), nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    product: Mapped["Product"] = relationship("Product", back_populates="stock_movements")


class ProductImage(Base):
    __tablename__ = "product_images"
    __table_args__ = (
        CheckConstraint(
            "image_role IN ('legacy_unknown', 'exact_model', 'family_representative')",
            name="ck_product_images_image_role",
        ),
        Index(
            "uq_product_images_one_primary",
            "product_id",
            unique=True,
            postgresql_where=text("is_primary IS TRUE"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    image_url: Mapped[str] = mapped_column(String(500), nullable=False)
    image_role: Mapped[str] = mapped_column(
        String(32), nullable=False, default="legacy_unknown", server_default="legacy_unknown"
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    display_order: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    product: Mapped["Product"] = relationship("Product", back_populates="images")
