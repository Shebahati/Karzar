import { z } from "zod";

import { env } from "@/config/env";
import { apiClient, withStepUp } from "@/lib/api-client";

const BASE = "/users/catalog-managers";
const idSchema = z.number().int().positive().max(Number.MAX_SAFE_INTEGER);
const createSchema = z.strictObject({
  phone_number: z.string().regex(/^09[0-9]{9}$/),
  full_name: z.string().trim().min(2).max(100),
  password: z.string().min(8).max(72).refine((value) => new TextEncoder().encode(value).length <= 72),
});
const statusSchema = z.strictObject({ is_active: z.boolean() });
const responseSchema = z.object({
  id: idSchema,
  phone_number: z.string().regex(/^09[0-9]{9}$/),
  full_name: z.string().nullable(),
  role: z.literal("catalog_manager"),
  is_active: z.boolean(),
});
export type CatalogManagerCreate = z.infer<typeof createSchema>;
export type CatalogManager = z.infer<typeof responseSchema>;

function config(token: string) {
  if (env.USE_MOCK) throw new Error("STAFF_MOCK_UNAVAILABLE");
  return withStepUp(z.string().trim().min(1).parse(token));
}

export function validCatalogManagerCreate(payload: CatalogManagerCreate): boolean {
  return createSchema.safeParse(payload).success;
}

export const catalogManagers = {
  async create(payload: CatalogManagerCreate, stepUpToken: string): Promise<CatalogManager> {
    const body = createSchema.parse(payload);
    const { data } = await apiClient.post<unknown>(BASE, body, config(stepUpToken));
    const saved = responseSchema.parse(data);
    if (saved.is_active || saved.phone_number !== body.phone_number) throw new Error("UNEXPECTED_STAFF_ACCOUNT");
    return saved;
  },
  async setStatus(id: number, isActive: boolean, stepUpToken: string): Promise<CatalogManager> {
    const body = statusSchema.parse({ is_active: isActive });
    const { data } = await apiClient.patch<unknown>(BASE + "/" + idSchema.parse(id), body, config(stepUpToken));
    const saved = responseSchema.parse(data);
    if (saved.id !== id || saved.is_active !== isActive) throw new Error("UNEXPECTED_STAFF_ACCOUNT");
    return saved;
  },
};
