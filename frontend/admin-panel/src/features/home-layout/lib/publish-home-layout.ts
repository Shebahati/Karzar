import { internalAdminHeaders } from "@/lib/internal-admin-headers";
import {
  normalizeHomeLayoutPack,
  type HomeLayoutPack,
} from "@/entities/home-layout";

export async function publishHomeLayoutPack(pack: HomeLayoutPack): Promise<{
  fileOk: boolean;
  publishedAt?: string | null;
  detail?: string;
  pack?: HomeLayoutPack;
}> {
  const payload: HomeLayoutPack = {
    version: 1,
    publishedAt: pack.publishedAt || new Date().toISOString(),
    sections: Array.isArray(pack.sections) ? pack.sections : [],
  };

  const fileRes = await fetch("/api/home-layout/publish", {
    method: "POST",
    headers: { ...internalAdminHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!fileRes.ok) {
    let detail = `file_publish_${fileRes.status}`;
    try {
      const err = (await fileRes.json()) as {
        error?: string;
        message_fa?: string;
        issues?: { message: string }[];
      };
      if (err.message_fa) {
        detail = err.message_fa;
      } else if (err.issues?.length) {
        detail = err.issues.map((i) => i.message).join("؛ ");
      } else if (err.error) {
        detail = err.error;
      }
    } catch {
      /* keep status detail */
    }
    return { fileOk: false, detail };
  }

  try {
    const data = (await fileRes.json()) as {
      ok?: unknown;
      verified?: unknown;
      publishedAt?: unknown;
    };
    if (
      data.ok !== true ||
      data.verified !== true ||
      typeof data.publishedAt !== "string" ||
      !Number.isFinite(Date.parse(data.publishedAt))
    ) {
      return {
        fileOk: false,
        detail: "انتشار تأیید نشد؛ پاسخ تأیید فروشگاه نامعتبر است.",
      };
    }
    const refreshed = normalizeHomeLayoutPack({
      ...payload,
      publishedAt: data.publishedAt,
    });
    return {
      fileOk: true,
      publishedAt: refreshed.publishedAt,
      pack: refreshed,
    };
  } catch {
    return {
      fileOk: false,
      detail: "انتشار تأیید نشد؛ دریافت پاسخ معتبر از فروشگاه ممکن نبود.",
    };
  }
}

export async function loadHomeLayoutPack(): Promise<HomeLayoutPack> {
  const res = await fetch("/api/home-layout/publish", { cache: "no-store", headers: internalAdminHeaders() });
  if (!res.ok) {
    throw new Error(`بارگذاری تنظیمات صفحه اصلی ناموفق بود (HTTP ${res.status})`);
  }
  return normalizeHomeLayoutPack(await res.json());
}
