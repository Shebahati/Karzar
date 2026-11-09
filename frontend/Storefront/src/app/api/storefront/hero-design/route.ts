import { NextResponse } from "next/server";
import { readPublishedHeroDesignPack } from "@/features/home/hero-design-server";

export const dynamic = "force-dynamic";

function normalizeEtag(value: string | null): string | undefined {
  if (!value) return undefined;
  return value.replace(/^"|"$/g, "");
}

/** Same-origin BFF: SSR and browser use identical hero source selection. */
export async function GET(request: Request) {
  const ifNoneMatch = normalizeEtag(request.headers.get("if-none-match"));
  const read = await readPublishedHeroDesignPack({ ifNoneMatch });

  if (read.notModified && read.etag) {
    return new NextResponse(null, {
      status: 304,
      headers: {
        ETag: `"${read.etag}"`,
        "Cache-Control": "no-store",
        "X-Hero-Design-Source": read.source,
      },
    });
  }

  const body = {
    source: read.source,
    etag: read.etag,
    revisionId: read.revisionId,
    packSha256: read.packSha256,
    pack: read.pack,
    apiErrorStatus: read.apiErrorStatus,
  };

  const headers: HeadersInit = {
    "Cache-Control": "no-store",
    "X-Hero-Design-Source": read.source,
  };
  if (read.etag) {
    headers.ETag = `"${read.etag}"`;
  }

  return NextResponse.json(body, { status: read.pack ? 200 : 503, headers });
}
