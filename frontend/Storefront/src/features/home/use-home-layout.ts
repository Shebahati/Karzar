"use client";

import { useQuery } from "@tanstack/react-query";
import {
  defaultHomeLayoutPack,
  normalizeHomeLayoutPack,
  type HomeLayoutPack,
} from "@/types/home-layout";

const PLACEHOLDER_PACK = defaultHomeLayoutPack();

async function fetchHomeLayoutPack(): Promise<HomeLayoutPack> {
  const res = await fetch("/api/storefront/home-layout", { cache: "no-store" });
  if (!res.ok) throw new Error(`home_layout_read_${res.status}`);
  return normalizeHomeLayoutPack(await res.json());
}

export function useHomeLayoutPack() {
  return useQuery({
    queryKey: ["home-layout-pack"],
    queryFn: fetchHomeLayoutPack,
    staleTime: 30_000,
    retry: false,
    placeholderData: PLACEHOLDER_PACK,
  });
}
