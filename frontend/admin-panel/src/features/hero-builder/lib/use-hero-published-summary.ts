"use client";

import { useCallback, useEffect, useState } from "react";

import { env } from "@/config/env";
import { loadHeroPublishedSummary, type HeroPublishedSummary } from "./hero-published-api";

export type PublishedSummaryState =
  | { status: "idle" | "loading" }
  | { status: "ready"; summary: HeroPublishedSummary }
  | { status: "unavailable"; reason: "mock" | "error" | "not_found" };

export function useHeroPublishedSummary() {
  const [state, setState] = useState<PublishedSummaryState>(() =>
    env.USE_MOCK ? { status: "loading" } : { status: "loading" },
  );

  const reload = useCallback(async () => {
    setState({ status: "loading" });
    const summary = await loadHeroPublishedSummary();
    if (!summary) {
      setState({
        status: "unavailable",
        reason: env.USE_MOCK ? "mock" : "error",
      });
      return;
    }
    setState({ status: "ready", summary });
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  return { state, reload };
}
