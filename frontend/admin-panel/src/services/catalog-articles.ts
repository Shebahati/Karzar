import { z } from "zod";

import { apiClient } from "@/lib/api-client";

const BASE = "/admin/catalog-content/articles";
export const ARTICLE_PAGE_SIZE = 20;
const idSchema = z.number().int().positive().max(Number.MAX_SAFE_INTEGER);
const countSchema = z.number().int().nonnegative();
const textBlock = z.strictObject({
  type: z.enum(["paragraph", "heading"]),
  text: z.string().min(1).max(20000),
});
const listBlock = z.strictObject({
  type: z.literal("list"),
  items: z.array(z.string().min(1).max(2000)).min(1).max(100),
});
const blockSchema = z.union([textBlock, listBlock]);
const blocksSchema = z.array(blockSchema).max(200);
export type ArticleBlock = z.infer<typeof blockSchema>;

const titleSchema = z.string().min(1).max(255);
const excerptSchema = z.string().min(1).max(10000);
const minutesSchema = z.number().int().min(1).max(180);
const slugSchema = z.string().min(1).max(200).regex(/^[\p{L}\p{M}\p{N}\p{Pc}]+(?:-[\p{L}\p{M}\p{N}\p{Pc}]+)*$/u);
const draftSchema = z.object({
  id: idSchema,
  slug: z.string(),
  title: z.string(),
  excerpt: z.string(),
  reading_minutes: z.number().int(),
  is_published: z.literal(false),
  blocks: z.array(blockSchema).nullable(),
  blocks_editable: z.boolean(),
}).refine((draft) => draft.blocks_editable === (draft.blocks !== null));
const pageSchema = z.object({
  items: z.array(draftSchema),
  total: countSchema,
  skip: countSchema,
  limit: z.number().int().positive(),
});
const createSchema = z.strictObject({
  slug: slugSchema,
  title: titleSchema,
  excerpt: excerptSchema,
  reading_minutes: minutesSchema,
  blocks: blocksSchema,
});
const patchSchema = z.strictObject({
  title: titleSchema.optional(),
  excerpt: excerptSchema.optional(),
  reading_minutes: minutesSchema.optional(),
  blocks: blocksSchema.optional(),
}).refine((payload) => Object.values(payload).some((value) => value !== undefined));

export type ArticleDraft = z.infer<typeof draftSchema>;
export type ArticleCreate = z.infer<typeof createSchema>;
export type ArticlePatch = z.infer<typeof patchSchema>;

function pathFor(id: number) {
  return BASE + "/" + idSchema.parse(id);
}

function parseDraft(data: unknown, expectedId?: number) {
  const draft = draftSchema.parse(data);
  if (expectedId !== undefined && draft.id !== expectedId) throw new Error("Unexpected draft");
  return draft;
}

/** Never call the legacy CMS or publication endpoints. */
export const catalogArticles = {
  async list(skip: number) {
    const { data } = await apiClient.get<unknown>(BASE, {
      params: { skip: countSchema.parse(skip), limit: ARTICLE_PAGE_SIZE },
    });
    return pageSchema.parse(data);
  },
  async read(id: number) {
    const { data } = await apiClient.get<unknown>(pathFor(id));
    return parseDraft(data, id);
  },
  async create(payload: ArticleCreate) {
    const { data } = await apiClient.post<unknown>(BASE, createSchema.parse(payload));
    return parseDraft(data);
  },
  async patch(id: number, payload: ArticlePatch) {
    const { data } = await apiClient.patch<unknown>(pathFor(id), patchSchema.parse(payload));
    return parseDraft(data, id);
  },
};
