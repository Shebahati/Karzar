import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { Hero } from "@/components/home/hero";

describe("Hero API mode unavailable", () => {
  it("does not render legacy carousel when api source has no pack", () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    const html = renderToStaticMarkup(
      <QueryClientProvider client={queryClient}>
        <Hero
          initialDesignedHeroPack={null}
          initialHeroDesignMeta={{ source: "api", readStatus: "unavailable" }}
        />
      </QueryClientProvider>,
    );

    expect(html).toContain("بارگذاری هیرو در حال حاضر ممکن نیست");
    expect(html).not.toContain("هیرو دسته‌بندی‌های کارزار");
  });
});
