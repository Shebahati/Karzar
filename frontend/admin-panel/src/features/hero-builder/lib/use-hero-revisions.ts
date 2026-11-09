"use client";

import { useCallback, useEffect, useState } from "react";

import { listHeroRevisions } from "./hero-publication-api";
import type { HeroRevisionSummaryDto } from "./hero-publication-types";

export type HeroRevisionsState =
  | { status: "idle" | "loading" }
  | { status: "ready"; items: HeroRevisionSummaryDto[]; total: number }
  | { status: "error"; message: string };

export function useHeroRevisions(enabled = true) {
  const [state, setState] = useState<HeroRevisionsState>({ status: "idle" });

  const reload = useCallback(async () => {
    if (!enabled) {
      setState({ status: "idle" });
      return;
    }
    setState({ status: "loading" });
    try {
      const data = await listHeroRevisions(30, 0);
      setState({ status: "ready", items: data.items, total: data.total });
    } catch (err) {
      setState({
        status: "error",
        message: err instanceof Error ? err.message : "بارگذاری تاریخچه ناموفق بود",
      });
    }
  }, [enabled]);

  useEffect(() => {
    void reload();
  }, [reload]);

  return { state, reload };
}
