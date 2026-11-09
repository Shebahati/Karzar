"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { PublishedHeroPack } from "@/entities/hero";

import { validateHeroPack } from "./hero-publication-api";
import type { HeroValidationErrorDto } from "./hero-publication-types";

export type HeroServerValidationState =
  | { status: "idle" }
  | { status: "checking" }
  | { status: "valid"; packJson: string }
  | { status: "invalid"; errors: HeroValidationErrorDto[]; packJson: string }
  | { status: "stale"; packJson: string }
  | { status: "error"; message: string };

/**
 * Validates the exact pack JSON that would be published (canonical baseline + editor deltas).
 * `packJson` is stablePackJson output; null means no publishable draft — never validate.
 */
export function useHeroServerValidation(packJson: string | null, enabled: boolean) {
  const [state, setState] = useState<HeroServerValidationState>({ status: "idle" });
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const seqRef = useRef(0);
  const latestPackJsonRef = useRef(packJson);

  useEffect(() => {
    latestPackJsonRef.current = packJson;
  }, [packJson]);

  const runValidate = useCallback(async () => {
    if (!enabled || !packJson) {
      setState({ status: "idle" });
      return;
    }
    const seq = ++seqRef.current;
    const submittedJson = packJson;
    setState({ status: "checking" });
    try {
      const pack = JSON.parse(submittedJson) as PublishedHeroPack;
      const result = await validateHeroPack(pack);
      if (seq !== seqRef.current) return;
      if (submittedJson !== latestPackJsonRef.current) {
        setState({ status: "stale", packJson: submittedJson });
        return;
      }
      if (result.valid) {
        setState({ status: "valid", packJson: submittedJson });
      } else {
        setState({ status: "invalid", errors: result.errors, packJson: submittedJson });
      }
    } catch (err) {
      if (seq !== seqRef.current) return;
      setState({
        status: "error",
        message: err instanceof Error ? err.message : "اعتبارسنجی سرور ناموفق بود",
      });
    }
  }, [enabled, packJson]);

  useEffect(() => {
    if (!enabled || !packJson) {
      setState({ status: "idle" });
      return;
    }
    setState((prev) => {
      if (prev.status === "valid" || prev.status === "invalid") {
        if ("packJson" in prev && prev.packJson !== packJson) {
          return { status: "stale", packJson: prev.packJson };
        }
      }
      return prev;
    });
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = setTimeout(() => {
      void runValidate();
    }, 500);
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, [enabled, packJson, runValidate]);

  return { state, runValidate };
}
