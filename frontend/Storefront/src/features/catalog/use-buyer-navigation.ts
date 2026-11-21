"use client";

import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { buildBuyerNavigation, type BuyerNavigationModel } from "@/config/buyer-navigation";
import {
  buildPublishedBuyerNavigation,
  resolveLegacyBuyerGroupKey,
  validatePublishedL1Groups,
} from "@/config/published-buyer-navigation";
import { catalogKeys } from "@/features/catalog/keys";
import { catalogService } from "@/services/catalog";
import type { CategoryTreeNode } from "@/types/category";

export type BuyerNavigationSource =
  | "loading"
  | "published"
  | "all-disabled"
  | "unconfigured-compatibility"
  | "api-unavailable-compatibility"
  | "legacy-gated"
  | "invalid-publication-compatibility";

const EMPTY: BuyerNavigationModel = { groups: [], legacyAccess: [] };

/** One canonical data source for desktop, mobile, home and catalog browse. */
export function useBuyerNavigation(tree: CategoryTreeNode[]) {
  // Deliberate safe cutover: no automatic L1 regrouping before parity sign-off.
  const cutoverEnabled = process.env.NEXT_PUBLIC_CANON_L1_NAV_ENABLED === "true";
  const query = useQuery({
    queryKey: catalogKeys.publishedNavGroups(),
    queryFn: () => catalogService.getPublishedNavGroups(),
    enabled: cutoverEnabled,
    retry: false,
    staleTime: 30_000,
  });

  return useMemo(() => {
    const legacy = buildBuyerNavigation(tree);
    if (!cutoverEnabled) {
      return {
        model: legacy,
        source: "legacy-gated" as BuyerNavigationSource,
        isLoading: false,
        resolveKey: (key: string | null) =>
          key && legacy.groups.some((group) => group.navigationKey === key) ? key : null,
      };
    }
    if (query.isPending) {
      return {
        model: EMPTY,
        source: "loading" as BuyerNavigationSource,
        isLoading: true,
        resolveKey: (_key: string | null) => null as string | null,
      };
    }
    if (query.isError || !query.data) {
      return {
        model: legacy,
        source: "api-unavailable-compatibility" as BuyerNavigationSource,
        isLoading: false,
        resolveKey: (key: string | null) =>
          key && legacy.groups.some((group) => group.navigationKey === key) ? key : null,
      };
    }
    if (!query.data.configured) {
      return {
        model: legacy,
        source: "unconfigured-compatibility" as BuyerNavigationSource,
        isLoading: false,
        resolveKey: (key: string | null) =>
          key && legacy.groups.some((group) => group.navigationKey === key) ? key : null,
      };
    }
    const invalid = validatePublishedL1Groups(tree, query.data.data, query.data.disabled_root_category_ids);
    if (invalid.length > 0) {
      return {
        model: legacy,
        source: "invalid-publication-compatibility" as BuyerNavigationSource,
        isLoading: false,
        issues: invalid,
        resolveKey: (key: string | null) =>
          key && legacy.groups.some((group) => group.navigationKey === key) ? key : null,
      };
    }
    const model = buildPublishedBuyerNavigation(tree, query.data.data, query.data.disabled_root_category_ids);
    return {
      model,
      source: (query.data.data.length ? "published" : "all-disabled") as BuyerNavigationSource,
      isLoading: false,
      resolveKey: (key: string | null) => resolveLegacyBuyerGroupKey(key, legacy, model),
    };
  }, [tree, query.data, query.isPending, query.isError, cutoverEnabled]);
}
