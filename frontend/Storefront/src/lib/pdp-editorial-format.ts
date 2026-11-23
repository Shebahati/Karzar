/**
 * Safe, dependency-free subset of Markdown used by product editorial content.
 * The renderer creates React nodes (never HTML strings or dangerouslySetInnerHTML).
 * Image markers are handled separately by parseEditorialBlocks.
 */
import { parseEditorialBlocks } from "@/lib/pdp-description";

export type EditorialTextBlock =
  | { type: "paragraph"; text: string }
  | { type: "heading"; level: 2 | 3 | 4; text: string }
  | { type: "list"; ordered: boolean; items: string[] }
  | { type: "table"; headers: string[]; rows: string[][] };

function tableCells(line: string | undefined): string[] | null {
  if (!line || !line.includes("|")) return null;
  const cells = line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((s) => s.trim());
  return cells.length >= 2 && cells.every(Boolean) ? cells : null;
}

function isTableDivider(cells: string[] | null, count: number): boolean {
  return cells !== null && cells.length === count && cells.every((s) => /^:?-{3,}:?$/.test(s));
}

function listItem(line: string): { ordered: boolean; text: string } | null {
  const unordered = line.match(/^\s*(?:[-*+•])\s+(.+)$/);
  if (unordered) return { ordered: false, text: unordered[1]!.trim() };
  const ordered = line.match(/^\s*\d+[.)]\s+(.+)$/);
  return ordered ? { ordered: true, text: ordered[1]!.trim() } : null;
}

/** Preserve old plain paragraphs; support headings, lists and GFM-style pipe tables. */
export function parseEditorialTextBlocks(text: string): EditorialTextBlock[] {
  const lines = text.replace(/\r\n/g, "\n").split("\n");
  const result: EditorialTextBlock[] = [];
  let paragraph: string[] = [];

  const flushParagraph = () => {
    if (paragraph.length) {
      result.push({ type: "paragraph", text: paragraph.join("\n") });
      paragraph = [];
    }
  };

  for (let i = 0; i < lines.length;) {
    const raw = lines[i]!;
    const trimmed = raw.trim();
    if (!trimmed) {
      flushParagraph();
      i += 1;
      continue;
    }

    const heading = trimmed.match(/^(#{2,4})\s+(.+)$/);
    if (heading) {
      flushParagraph();
      result.push({ type: "heading", level: heading[1]!.length as 2 | 3 | 4, text: heading[2]!.trim() });
      i += 1;
      continue;
    }

    const headers = tableCells(raw);
    if (headers && isTableDivider(tableCells(lines[i + 1]), headers.length)) {
      const rows: string[][] = [];
      let next = i + 2;
      while (next < lines.length) {
        const row = tableCells(lines[next]);
        if (!row || row.length !== headers.length) break;
        rows.push(row);
        next += 1;
      }
      if (rows.length) {
        flushParagraph();
        result.push({ type: "table", headers, rows });
        i = next;
        continue;
      }
    }

    const firstListItem = listItem(raw);
    if (firstListItem) {
      flushParagraph();
      const items: string[] = [];
      const ordered = firstListItem.ordered;
      while (i < lines.length) {
        const item = listItem(lines[i]!);
        if (!item || item.ordered !== ordered) break;
        items.push(item.text);
        i += 1;
      }
      result.push({ type: "list", ordered, items });
      continue;
    }

    paragraph.push(raw);
    i += 1;
  }

  flushParagraph();
  return result;
}

/** Prevent Markdown syntax and embedded images leaking into SEO fallbacks. */
export function editorialPlainText(text: string | null | undefined): string {
  return parseEditorialBlocks(text).flatMap((block) => {
    if (block.type === "image") return [];
    return parseEditorialTextBlocks(block.text).map((part) => {
      if (part.type === "table") return part.rows.map((row) => row.join(" ")).join(" ");
      if (part.type === "list") return part.items.join(" ");
      return part.text;
    });
  }).join(" ").replace(/(\*\*|__|[\x60])/g, "").replace(/\s+/g, " ").trim();
}
