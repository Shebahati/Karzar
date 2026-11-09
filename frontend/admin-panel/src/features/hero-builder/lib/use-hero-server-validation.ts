"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { PublishedHeroPack } from "@/entities/hero";
import { env } from "@/config/env";

import { validateHeroPack } from "./hero-publication-api";
import type { HeroValidationErrorDto } from "./hero-publication-types";

export type HeroServerValidationState =
  | { status: "idle" }
  | { status: "checking" }
  | { status: "valid" }
  | { status: "invalid"; errors: HeroValidationErrorDto[] }
  | { status: "error"; message: string };

export function useHeroServerValidation(pack: PublishedHeroPack | null, enabled: boolean) {
  const [state, setState] = useState<HeroServerValidationState>({ status: "idle" });
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const runValidate = useCallback(async () => {
    if (!enabled || !pack) {
      setState({ status: "idle" });
      return;
    }
    setState({ status: "checking" });
    try {
      const result = await validateHeroPack(pack);
      if (result.valid) {
        setState({ status: "valid" });
      } else {
        setState({ status: "invalid", errors: result.errors });
      }
    } catch (err) {
      setState({
        status: "error",
        message: err instanceof Error ? err.message : "اعتبارسنجی سرور ناموفق بود",
      });
    }
  }, [enabled, pack]);

  useEffect(() => {
    if (!enabled || env.USE_MOCK) {
      setState({ status: "idle" });
      return;
    }
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = setTimeout(() => {
      void runValidate();
    }, 600);
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, [enabled, pack, runValidate]);

  return { state, runValidate };
}
