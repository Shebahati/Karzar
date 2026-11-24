/** Feature labels — API-first with local fallback (decision 12-A). */

"use client";

import { useEffect, useSyncExternalStore } from "react";
import { catalogService } from "@/services/catalog";
import registry from "@/lib/pdp-spec-registry.json";

// The audited registry is the single local source of labels.
const FALLBACK_LABELS: Record<string, string> = registry.flat_labels;

let cachedLabels: Record<string, string> | null = null;
let inflight: Promise<Record<string, string>> | null = null;
let version = 0;
const listeners = new Set<() => void>();

function notifyLabelsChanged() {
  version += 1;
  listeners.forEach((listener) => listener());
}

function subscribeLabels(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function getLabelsVersion() {
  return version;
}

export function getFeatureLabelSync(key: string): string {
  return cachedLabels?.[key] ?? FALLBACK_LABELS[key] ?? key;
}

export async function loadFeatureLabels(): Promise<Record<string, string>> {
  if (cachedLabels) return cachedLabels;
  if (inflight) return inflight;

  inflight = catalogService
    .getSpecLabels()
    .then((labels) => {
      cachedLabels = { ...FALLBACK_LABELS, ...labels };
      notifyLabelsChanged();
      return cachedLabels;
    })
    .catch(() => {
      cachedLabels = { ...FALLBACK_LABELS };
      notifyLabelsChanged();
      return cachedLabels;
    })
    .finally(() => {
      inflight = null;
    });

  return inflight;
}

export function getFeatureLabel(key: string): string {
  return getFeatureLabelSync(key);
}

/** Subscribe so filter chips/panels re-render after labels load from API. */
export function useFeatureLabelsReady(): void {
  useSyncExternalStore(subscribeLabels, getLabelsVersion, getLabelsVersion);

  useEffect(() => {
    void loadFeatureLabels();
  }, []);
}

export function useFeatureLabel(key: string): string {
  useFeatureLabelsReady();
  return getFeatureLabelSync(key);
}
