import { apiClient } from "@/lib/api-client";
import type { PaginatedResponse } from "@/types/common";

export interface AbandonedCartItem {
  product_id: number;
  quantity: number;
  product_name: string | null;
  product_sku: string | null;
  manufacturer_code: string | null;
  unit_price_estimate: string | null;
  line_total_estimate: string | null;
  is_available: boolean;
  is_missing_product: boolean;
  thumbnail_url: string | null;
}

export interface AbandonedCartSummary {
  cart_id: number;
  user_id: number | null;
  is_guest: boolean;
  customer_name: string;
  customer_phone: string | null;
  product_line_count: number;
  item_count: number;
  cart_value: string;
  cart_value_is_estimate: boolean;
  cart_value_is_complete: boolean;
  last_activity_at: string;
  items: AbandonedCartItem[];
}

export const abandonedCartsService = {
  async list(params: { skip?: number; limit?: number; inactive_hours?: number; page?: number; page_size?: number } = {}) {
    const { data } = await apiClient.get<PaginatedResponse<AbandonedCartSummary>>(
      "/abandoned-carts",
      { params },
    );
    return data;
  },
};
