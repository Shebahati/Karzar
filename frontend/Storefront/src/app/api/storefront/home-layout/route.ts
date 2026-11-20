import { promises as fs } from "node:fs";
import path from "node:path";
import { NextResponse } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

function sourceFile(): { file: string; source: "shared" | "static" } {
  const dir = process.env.HOME_LAYOUT_SHARED_DIR?.trim();
  if (dir) {
    if (!path.isAbsolute(dir)) throw new Error("HOME_LAYOUT_SHARED_DIR must be absolute");
    return { file: path.join(dir, "home-layout.json"), source: "shared" };
  }
  return {
    file: path.join(process.cwd(), "public", "home-layout.json"),
    source: "static",
  };
}

/** A runtime read: the browser must never be served the image-baked JSON in shared mode. */
export async function GET() {
  try {
    const { file, source } = sourceFile();
    const data: unknown = JSON.parse(await fs.readFile(file, "utf8"));
    if (
      !data ||
      typeof data !== "object" ||
      (data as { version?: unknown }).version !== 1 ||
      !Array.isArray((data as { sections?: unknown }).sections) ||
      !(data as { sections: unknown[] }).sections.length
    ) {
      throw new Error("invalid home-layout pack");
    }
    return NextResponse.json(data, {
      headers: {
        "Cache-Control": "no-store",
        "X-Home-Layout-Source": source,
      },
    });
  } catch {
    // In shared mode, do NOT silently fall back to an outdated bundled layout.
    return NextResponse.json(
      { error: "home_layout_unavailable" },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }
}
