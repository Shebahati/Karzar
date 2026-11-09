import { Container } from "@/components/ui/container";

/** API-read mode: intentional empty state — never the legacy CMS/orb carousel. */
export function HeroDesignUnavailable() {
  return (
    <section
      aria-label="هیرو کارزار"
      className="flex min-h-[40svh] w-full items-center justify-center bg-secondary md:min-h-[52svh]"
    >
      <Container className="py-12 text-center">
        <p className="text-base font-bold text-foreground">
          بارگذاری هیرو در حال حاضر ممکن نیست.
        </p>
        <p className="mt-2 text-sm text-muted-foreground">
          لطفاً چند لحظه دیگر صفحه را بازخوانی کنید.
        </p>
      </Container>
    </section>
  );
}
