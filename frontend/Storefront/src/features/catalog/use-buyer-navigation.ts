"use client";

import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { buildBuyerNavigation, type BuyerNavigationModel } from "@/config/buyer-navigation";
import {
  buildPublishedBuyerNavigation,
  resolveLegacyBuyerGroupKey,
} from "@/config/published-buyer-navigation";
import { catalogKeys } from "@/features/catalog/keys";
import { catalogService } from "@/services/catalog";
import type { CategoryTreeNode } from "@/types/category";

export type BuyerNavigationSource =
  | "loading"
  | "published"
  | "all-disabled"
  | "unconfigured-compatibility"
  | "api-unavailable-compatibility";

const EMPTY: BuyerNavigationModel = { groups: [], legacyAccess: [] };

/** One canonical data source for desktop, mobile, home and catalog browse. */
export function useBuyerNavigation(tree: CategoryTreeNode[]) {
  const query = useQuery({
    queryKey: catalogKeys.publishedNavGroups(),
    queryFn: () => catalogService.getPublishedNavGroups(),
    retry: false,
    staleTime: 30_000,
  });

  return useMemo(() => {
    const legacy = buildBuyerNavigation(tree);
    if (query.isPending) {
      return {
        model: EMPTY,
        source: "loading" as BuyerNavigationSource,
        isLoading: true,
        resolveKey: (_key: string | null) => null as string | null,
      };
    }
    if (query.isError) {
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
    const model = buildPublishedBuyerNavigation(tree, query.data.data);
    return {
      model,
      source: (query.data.data.length ? "published" : "all-disabled") as BuyerNavigationSource,
      isLoading: false,
      resolveKey: (key: string | null) => resolveLegacyBuyerGroupKey(key, legacy, model),
    };
  }, [tree, query.data, query.isPending, query.isError]);
}
