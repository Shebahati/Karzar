"use client";

import { useEffect, useState } from "react";
import { env } from "@/config/env";
import { loadHeroPublishedSummary, type HeroPublishedSummary } from "./hero-published-api";

export type PublishedSummaryState =
  | { status: "idle" | "loading" }
  | { status: "ready"; summary: HeroPublishedSummary }
  | { status: "unavailable"; reason: "mock" | "error" | "not_found" };

export function useHeroPublishedSummary(): PublishedSummaryState {
  const [state, setState] = useState<PublishedSummaryState>(() =>
    env.USE_MOCK ? { status: "unavailable", reason: "mock" } : { status: "loading" },
  );

  useEffect(() => {
    if (env.USE_MOCK) {
      return;
    }
    let cancelled = false;
    void (async () => {
      const summary = await loadHeroPublishedSummary();
      if (cancelled) return;
      if (!summary) {
        setState({ status: "unavailable", reason: "error" });
        return;
      }
      setState({ status: "ready", summary });
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  return state;
}
