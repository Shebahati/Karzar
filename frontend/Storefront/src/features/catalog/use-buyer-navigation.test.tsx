import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CategoryTreeNode } from "@/types/category";
import { catalogService } from "@/services/catalog";
import { useBuyerNavigation } from "./use-buyer-navigation";

vi.mock("@/services/catalog", () => ({
  catalogService: { getPublishedNavGroups: vi.fn() },
}));

const tree: CategoryTreeNode[] = [{
  id: 9,
  name: "دستگاه‌های صنعتی",
  slug: "industrial-machines",
  parent_id: null,
  product_count: 12,
  subcategories: [],
}];

const publicGroups = {
  configured: true,
  disabled_root_category_ids: [] as number[],
  data: [{
    id: 1,
    slug: "machines",
    label: "ماشین‌آلات",
    sort_order: 0,
    highlight: false,
    root_category_ids: [9],
  }],
};

let root: Root | undefined;
let node: HTMLDivElement | undefined;

function Probe() {
  const state = useBuyerNavigation(tree);
  return (
    <output
      data-source={state.source}
      data-loading={String(state.isLoading)}
      data-count={String(state.model.groups.length)}
      data-keys={state.model.groups.map((group) => group.navigationKey).join(",")}
    />
  );
}

async function mount() {
  node = document.createElement("div");
  document.body.appendChild(node);
  root = createRoot(node);
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  await act(async () => {
    root?.render(
      <QueryClientProvider client={client}>
        <Probe />
      </QueryClientProvider>,
    );
  });
}

async function expectSource(source: string) {
  await vi.waitFor(() => {
    expect(node?.querySelector("output")?.getAttribute("data-source")).toBe(source);
  });
}

beforeEach(() => {
  vi.resetAllMocks();
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
});

afterEach(async () => {
  if (root) {
    await act(async () => {
      root?.unmount();
    });
  }
  root = undefined;
  node?.remove();
  node = undefined;
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("Canon D1 feature-gated buyer navigation", () => {
  it("keeps the legacy navigation and performs zero publication requests when OFF", async () => {
    vi.stubEnv("NEXT_PUBLIC_CANON_L1_NAV_ENABLED", "false");
    await mount();
    await expectSource("legacy-gated");
    expect(catalogService.getPublishedNavGroups).not.toHaveBeenCalled();
  });

  it("uses the published L1 model when enabled and configured", async () => {
    vi.stubEnv("NEXT_PUBLIC_CANON_L1_NAV_ENABLED", "true");
    vi.mocked(catalogService.getPublishedNavGroups).mockResolvedValue(publicGroups);
    await mount();
    await expectSource("published");
    expect(node?.querySelector("output")?.getAttribute("data-keys")).toBe("machines");
    expect(catalogService.getPublishedNavGroups).toHaveBeenCalledTimes(1);
  });

  it("treats intentionally all-disabled groups as empty rather than legacy", async () => {
    vi.stubEnv("NEXT_PUBLIC_CANON_L1_NAV_ENABLED", "true");
    vi.mocked(catalogService.getPublishedNavGroups).mockResolvedValue({
      configured: true,
      data: [],
      disabled_root_category_ids: [9],
    });
    await mount();
    await expectSource("all-disabled");
    expect(node?.querySelector("output")?.getAttribute("data-count")).toBe("0");
  });

  it("keeps legacy compatibility for a configuration not yet published", async () => {
    vi.stubEnv("NEXT_PUBLIC_CANON_L1_NAV_ENABLED", "true");
    vi.mocked(catalogService.getPublishedNavGroups).mockResolvedValue({
      configured: false,
      data: [],
      disabled_root_category_ids: [],
    });
    await mount();
    await expectSource("unconfigured-compatibility");
  });

  it("fails back to legacy on an unavailable published API", async () => {
    vi.stubEnv("NEXT_PUBLIC_CANON_L1_NAV_ENABLED", "true");
    vi.mocked(catalogService.getPublishedNavGroups).mockRejectedValue(
      new Error("local test: public API 503"),
    );
    await mount();
    await expectSource("api-unavailable-compatibility");
  });

  it("fails back to legacy rather than hiding products for stale L1 IDs", async () => {
    vi.stubEnv("NEXT_PUBLIC_CANON_L1_NAV_ENABLED", "true");
    vi.mocked(catalogService.getPublishedNavGroups).mockResolvedValue({
      ...publicGroups,
      data: [{ ...publicGroups.data[0], root_category_ids: [999] }],
    });
    await mount();
    await expectSource("invalid-publication-compatibility");
  });
});
