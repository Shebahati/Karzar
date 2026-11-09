import path from "node:path";

import {
  resolveHeroStudioE2eAssetPaths,
  teardownHeroStudioAssetLink,
} from "../src/features/hero-builder/lib/hero-studio-e2e-asset-link";

export default async function globalTeardown() {
  const adminRoot = path.resolve(__dirname, "..");
  teardownHeroStudioAssetLink(resolveHeroStudioE2eAssetPaths(adminRoot));
}
