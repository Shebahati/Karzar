import path from "node:path";

import {
  ensureHeroStudioAssetLink,
  resolveHeroStudioE2eAssetPaths,
} from "../src/features/hero-builder/lib/hero-studio-e2e-asset-link";

export default async function globalSetup() {
  const adminRoot = path.resolve(__dirname, "..");
  ensureHeroStudioAssetLink(resolveHeroStudioE2eAssetPaths(adminRoot));
}
