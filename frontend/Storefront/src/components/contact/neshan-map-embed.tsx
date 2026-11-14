import { Location } from "react-iconly";
import { STORE_MAPS_URL } from "@/lib/store-location";
import { cn } from "@/lib/utils";

type NeshanMapEmbedProps = {
  className?: string;
  /** Accessible description for the Neshan location link. */
  title?: string;
};

/**
 * Link-first location panel. The owner provided a Neshan short share URL, not
 * verified geographic coordinates or an embeddable place ID. Do not render the
 * previous (potentially wrong) place iframe as if it were the owner's pin.
 */
export function NeshanMapEmbed({
  className,
  title = "موقعیت دقیق فروشگاه کارزار در نشان",
}: NeshanMapEmbedProps) {
  return (
    <a
      href={STORE_MAPS_URL}
      target="_blank"
      rel="noopener noreferrer"
      aria-label={title}
      className={cn(
        "group flex min-h-[11.5rem] flex-col items-center justify-center gap-2.5 bg-muted px-5 py-6 text-center transition-colors hover:bg-primary/[0.04] sm:min-h-[13rem]",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary",
        "[@media(max-height:720px)]:min-h-[9.5rem]",
        className,
      )}
    >
      <span className="grid h-12 w-12 place-items-center rounded-full bg-primary/10 text-primary">
        <Location set="bold" size="large" primaryColor="#D02327" />
      </span>
      <span className="text-sm font-bold text-foreground">
        موقعیت فروشگاه در نقشهٔ نشان
      </span>
      <span className="max-w-sm text-xs leading-6 text-muted-foreground">
        برای مشاهدهٔ موقعیت دقیق و انتخاب مسیر، نقشه را در نشان باز کنید.
      </span>
      <span className="mt-1 text-xs font-bold text-primary group-hover:underline">
        مشاهدهٔ موقعیت در نشان
      </span>
    </a>
  );
}
