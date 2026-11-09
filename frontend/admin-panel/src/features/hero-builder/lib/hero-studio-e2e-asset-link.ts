import fs from "node:fs";
import path from "node:path";

export const HERO_STUDIO_E2E_MARKER = ".hero-studio-e2e-reborn5-symlink";
const RELATIVE_LINK = path.join("public", "images", "hero", "reborn-5");

export type HeroStudioE2eAssetPaths = {
  adminRoot: string;
  repoRoot: string;
  linkPath: string;
  sourcePath: string;
  markerPath: string;
};

export type HeroStudioAssetLinkResult = "reused" | "created";

export type HeroStudioOwnershipMarker = {
  v: 1;
  linkPath: string;
  sourcePath: string;
};

export function resolveSymlinkTarget(linkPath: string): string {
  const target = fs.readlinkSync(linkPath);
  return path.resolve(path.dirname(linkPath), target);
}

export function resolveHeroStudioE2eAssetPaths(adminRoot: string): HeroStudioE2eAssetPaths {
  const repoRoot = path.resolve(adminRoot, "../..");
  return {
    adminRoot,
    repoRoot,
    linkPath: path.join(adminRoot, RELATIVE_LINK),
    sourcePath: path.join(repoRoot, "frontend/Storefront/public/images/hero/reborn-5"),
    markerPath: path.join(adminRoot, HERO_STUDIO_E2E_MARKER),
  };
}

export function readOwnershipMarker(markerPath: string): HeroStudioOwnershipMarker | null {
  if (!fs.existsSync(markerPath)) {
    return null;
  }
  try {
    const raw = fs.readFileSync(markerPath, "utf8");
    const parsed = JSON.parse(raw) as HeroStudioOwnershipMarker;
    if (parsed?.v !== 1 || typeof parsed.linkPath !== "string" || typeof parsed.sourcePath !== "string") {
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

export function writeOwnershipMarker(markerPath: string, payload: HeroStudioOwnershipMarker): void {
  fs.writeFileSync(markerPath, `${JSON.stringify(payload)}\n`, "utf8");
}

function assertSourceExists(sourcePath: string): void {
  if (!fs.existsSync(sourcePath)) {
    throw new Error(`Hero asset source missing: ${sourcePath}`);
  }
}

function assertExpectedMarkerPayload(
  payload: HeroStudioOwnershipMarker,
  paths: HeroStudioE2eAssetPaths,
): void {
  if (payload.linkPath !== paths.linkPath || payload.sourcePath !== paths.sourcePath) {
    throw new Error("Hero Studio E2E ownership marker does not match expected paths");
  }
}

/**
 * Ensures Admin can serve Storefront reborn-5 hero assets during Playwright.
 * Reuses a pre-existing correct symlink without claiming ownership.
 */
export function ensureHeroStudioAssetLink(paths: HeroStudioE2eAssetPaths): HeroStudioAssetLinkResult {
  assertSourceExists(paths.sourcePath);
  fs.mkdirSync(path.dirname(paths.linkPath), { recursive: true });

  let stat: fs.Stats | null = null;
  try {
    stat = fs.lstatSync(paths.linkPath);
  } catch (err) {
    if ((err as NodeJS.ErrnoException).code !== "ENOENT") {
      throw err;
    }
  }

  if (stat) {
    if (stat.isSymbolicLink()) {
      const resolved = resolveSymlinkTarget(paths.linkPath);
      if (resolved === paths.sourcePath) {
        return "reused";
      }
      throw new Error(
        `Refusing to replace existing symlink at ${paths.linkPath} (points to ${resolved}, expected ${paths.sourcePath})`,
      );
    }
    if (stat.isDirectory()) {
      throw new Error(
        `Refusing to map hero assets: ${paths.linkPath} is an existing directory (not created by Hero Studio E2E)`,
      );
    }
    throw new Error(
      `Refusing to map hero assets: ${paths.linkPath} already exists and is not a symlink to the test source`,
    );
  }

  fs.symlinkSync(paths.sourcePath, paths.linkPath, "dir");
  writeOwnershipMarker(paths.markerPath, {
    v: 1,
    linkPath: paths.linkPath,
    sourcePath: paths.sourcePath,
  });
  return "created";
}

/**
 * Removes only a symlink this run created (ownership marker + matching target).
 * Never unlinks pre-existing symlinks, directories, or files.
 */
export function teardownHeroStudioAssetLink(paths: HeroStudioE2eAssetPaths): void {
  const payload = readOwnershipMarker(paths.markerPath);
  if (!payload) {
    if (fs.existsSync(paths.markerPath)) {
      fs.unlinkSync(paths.markerPath);
    }
    return;
  }

  try {
    assertExpectedMarkerPayload(payload, paths);
  } catch {
    fs.unlinkSync(paths.markerPath);
    return;
  }

  let stat: fs.Stats | null = null;
  try {
    stat = fs.lstatSync(paths.linkPath);
  } catch (err) {
    if ((err as NodeJS.ErrnoException).code === "ENOENT") {
      fs.unlinkSync(paths.markerPath);
      return;
    }
    throw err;
  }

  if (!stat.isSymbolicLink()) {
    fs.unlinkSync(paths.markerPath);
    return;
  }

  const resolved = resolveSymlinkTarget(paths.linkPath);
  if (resolved !== paths.sourcePath || resolved !== payload.sourcePath) {
    fs.unlinkSync(paths.markerPath);
    return;
  }

  fs.unlinkSync(paths.linkPath);
  fs.unlinkSync(paths.markerPath);
}
