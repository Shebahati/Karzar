/** Product types mirrored from app/schemas/product.py and app/db/models/product.py. */

import type { Brand, Category } from "./category";
import type { PaginatedResponse } from "./common";

export const STOCK_UNITS = ["piece", "kg", "meter", "pack"] as const;
export type StockUnit = (typeof STOCK_UNITS)[number];

export const STOCK_UNIT_LABELS: Record<StockUnit, string> = {
  piece: "عدد",
  kg: "کیلوگرم",
  meter: "متر",
  pack: "بسته",
};

export type CategoryBrief = Pick<Category, "id" | "name"> & {
  breadcrumb?: string[];
  hierarchy_label?: string | null;
};
export type BrandBrief = Pick<Brand, "id" | "name" | "country">;

/** Exact specifications dictionary shape for admin (C7). */
export interface ProductSpecificationsDict {
  technical_specs?: { key: string; value: string }[];
  features?: Record<string, boolean | string | string[] | number>;
  dimensions?: { key: string; value: number }[];
}

export type Specifications = ProductSpecificationsDict;

export interface ProductImage {
  id: number;
  url: string;
  is_primary: boolean;
}

export interface ProductSummary {
  id: number;
  sku: string;
  slug?: string | null;
  name: string;
  short_description?: string | null;
  thumbnail: string | null;
  /** Optional public PLP gallery previews; API may omit in some admin responses. */
  images?: ProductImage[];
  base_price: string | null;
  original_price: string | null;
  discount_percent: number | null;
  stock_status: string;
  availability: boolean;
  is_original: boolean;
  category: CategoryBrief | null;
  brand: BrandBrief | null;
}

export interface ProductDetail {
  id: number;
  sku: string;
  slug?: string | null;
  name: string;
  short_description?: string | null;
  description: string | null;
  meta_title?: string | null;
  meta_description?: string | null;
  category_id: number | null;
  brand_id: number | null;
  /** Phase 2A admin read — verified OEM identity; not on create/update payloads. */
  manufacturer_code?: string | null;
  /** Phase 2A admin read — engineering Product Type FK; assign via PT API. */
  product_type_id?: number | null;
  category: CategoryBrief | null;
  brand: BrandBrief | null;
  base_price: string | null;
  original_price: string | null;
  discount_percent: number | null;
  stock_quantity: string;
  stock_unit: StockUnit;
  stock_status: string;
  low_stock: boolean;
  availability: boolean;
  is_available?: boolean;
  warranty_text: string | null;
  weight_grams: string | null;
  package_length_cm?: string | null;
  package_width_cm?: string | null;
  package_height_cm?: string | null;
  shipping_is_fragile?: boolean | null;
  shipping_is_liquid?: boolean | null;
  shipping_class?: "parcel" | "freight_only" | null;
  is_original: boolean;
  tax_percent: string;
  is_active: boolean;
  pdf_catalog_url: string | null;
  hesabfa_category_override_code?: string | null;
  thumbnail: string | null;
  images: ProductImage[];
  specifications: Specifications;
  created_at: string;
  updated_at: string;
}

/** Payload for POST /products — matches ProductCreate. */
export interface ProductCreatePayload {
  sku: string;
  name: string;
  short_description?: string | null;
  description?: string | null;
  meta_title?: string | null;
  meta_description?: string | null;
  category_id: number;
  brand_id?: number | null;
  base_price?: number | null;
  original_price?: number | null;
  is_available: boolean;
  stock_unit: StockUnit;
  warranty_text?: string | null;
  weight_grams?: number | null;
  package_length_cm?: number | null;
  package_width_cm?: number | null;
  package_height_cm?: number | null;
  shipping_is_fragile?: boolean | null;
  shipping_is_liquid?: boolean | null;
  shipping_class?: "parcel" | "freight_only" | null;
  is_original: boolean;
  tax_percent: number;
  is_active: boolean;
  pdf_catalog_url?: string | null;
  specifications: Specifications;
}

/** Payload for PUT /products/{id} — matches ProductUpdate (no stock_quantity). */
export interface ProductUpdatePayload {
  sku?: string;
  name?: string;
  short_description?: string | null;
  description?: string | null;
  meta_title?: string | null;
  meta_description?: string | null;
  category_id?: number;
  brand_id?: number | null;
  base_price?: number | null;
  original_price?: number | null;
  is_available?: boolean;
  stock_unit?: StockUnit;
  warranty_text?: string | null;
  weight_grams?: number | null;
  package_length_cm?: number | null;
  package_width_cm?: number | null;
  package_height_cm?: number | null;
  shipping_is_fragile?: boolean | null;
  shipping_is_liquid?: boolean | null;
  shipping_class?: "parcel" | "freight_only" | null;
  is_original?: boolean;
  tax_percent?: number;
  is_active?: boolean;
  pdf_catalog_url?: string | null;
  specifications?: Specifications;
  hesabfa_category_override_code?: string | null;
}

export type ProductListResponse = PaginatedResponse<ProductSummary>;

export interface ProductListParams {
  skip?: number;
  limit?: number;
  category_id?: number;
  brand_id?: number;
  is_active?: boolean;
  is_deleted?: boolean;
  /** Mirror storefront facets for Admin read-only eligibility previews. */
  on_sale?: boolean;
  in_stock?: boolean;
  sort?: "discount_desc" | "newest";
  search?: string;
  min_price?: number;
  max_price?: number;
}

export interface ProductStockInfo {
  product_id: number;
  sku?: string;
  stock_quantity: string;
  stock_status: string;
  quantity?: string;
  unit?: StockUnit;
  low_stock?: boolean;
  availability?: boolean;
  is_available?: boolean;
}

export interface ProductStockAdjustPayload {
  delta: number;
  reason?: string | null;
}

export interface ProductAvailabilityPayload {
  is_available: boolean;
  reason?: string | null;
}

export interface ProductImageUploadResponse {
  id: number;
  url: string;
  is_primary: boolean;
}

/** Mirrors `ProductStatisticsResponse` — GET /products/statistics (super-admin only). */
export interface ProductStatisticsResponse {
  total_products: number;
  active_products: number;
  /** Deprecated zero — warehouse value is not stored on the site. */
  total_stock_value: string;
  /** Count of products with is_available=true (not a warehouse quantity). */
  total_stock_quantity: string;
  available_products?: number;
  categories: number;
  brands: number;
}

/** Mirrors `ProductChangeLogEntry` — GET /products/{id}/change-log. */
export interface ProductChangeLogEntry {
  id: number;
  product_id: number;
  field_name: string;
  old_value: string | null;
  new_value: string | null;
  reason: string | null;
  created_at: string;
}

export type ProductChangeLogListResponse = PaginatedResponse<ProductChangeLogEntry>;

/** Mirrors `ProductNamingPreviewResponse` — GET /products/{id}/naming-preview (read-only). */
export interface ProductNamingPreview {
  product_id: number;
  preview_source: string;
  current_name: string;
  proposed_name: string | null;
  state: string;
  confidence: string;
  naming_standard_version: string;
  profile: string | null;
  profile_resolution: string | null;
  warnings: string[];
  reason_codes: string[];
  used_fields: string[];
  omitted_fields: string[];
  governance: Record<string, boolean>;
  product_type: {
    id: number;
    code: string;
    name_fa: string;
    name_en: string | null;
    status: string;
  } | null;
  brand: { id: number; name: string; display_governed: boolean } | null;
  manufacturer_code: string | null;
  manufacturer_code_status: string;
  mutation_check?: {
    before: Record<string, unknown>;
    after: Record<string, unknown>;
    unchanged: boolean;
  };
}

/** Mirrors `BulkStockAdjustItem` / `BulkStockAdjustRequest` — POST /products/bulk/stock-adjust. */
export interface BulkStockAdjustItem {
  product_id: number;
  quantity_delta: number;
  reason?: string | null;
}

export interface BulkStockAdjustResponse {
  updated_product_ids: number[];
}
