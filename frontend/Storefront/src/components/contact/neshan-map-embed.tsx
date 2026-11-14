import { STORE_NESHAN_EMBED_URL } from "@/lib/store-location";
import { cn } from "@/lib/utils";

type NeshanMapEmbedProps = {
  className?: string;
  /** Accessible description for the embedded map. */
  title?: string;
};

/**
 * Owner-supplied Neshan place iframe. The iframe source is intentionally
 * centralized in store-location.ts to avoid stale or mismatched pins.
 */
export function NeshanMapEmbed({
  className,
  title = "نقشه فروشگاه کارزار روی نشان",
}: NeshanMapEmbedProps) {
  return (
    <div
      className={cn(
        "relative overflow-hidden rounded-xl bg-muted ring-1 ring-inset ring-border/60",
        className,
      )}
    >
      <div
        className={cn(
          "relative w-full",
          "h-[11.5rem] sm:h-[13rem]",
          "[@media(max-height:720px)]:h-[9.5rem]",
        )}
      >
        <iframe
          title={title}
          src={STORE_NESHAN_EMBED_URL}
          className="absolute inset-0 h-full w-full border-0"
          loading="lazy"
          allowFullScreen
          referrerPolicy="no-referrer-when-downgrade"
        />
      </div>
    </div>
  );
}
