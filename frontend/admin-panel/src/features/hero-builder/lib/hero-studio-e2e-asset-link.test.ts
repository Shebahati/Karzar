import fs from "node:fs";
import os from "node:os";
import path from "node:path";

import { afterEach, describe, expect, it } from "vitest";

import {
  ensureHeroStudioAssetLink,
  readOwnershipMarker,
  resolveHeroStudioE2eAssetPaths,
  resolveSymlinkTarget,
  teardownHeroStudioAssetLink,
} from "./hero-studio-e2e-asset-link";

function makeFixture() {
  const repoRoot = fs.mkdtempSync(path.join(os.tmpdir(), "hero-studio-e2e-"));
  const adminRoot = path.join(repoRoot, "frontend/admin-panel");
  const sourcePath = path.join(repoRoot, "frontend/Storefront/public/images/hero/reborn-5");

  fs.mkdirSync(sourcePath, { recursive: true });
  fs.writeFileSync(path.join(sourcePath, "probe.txt"), "ok", "utf8");

  const paths = resolveHeroStudioE2eAssetPaths(adminRoot);
  return { repoRoot, paths };
}

const fixtures: string[] = [];

afterEach(() => {
  while (fixtures.length) {
    const dir = fixtures.pop();
    if (dir) {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  }
});

describe("hero-studio-e2e-asset-link", () => {
  it("creates a symlink and ownership marker when absent", () => {
    const { repoRoot, paths } = makeFixture();
    fixtures.push(repoRoot);

    expect(ensureHeroStudioAssetLink(paths)).toBe("created");
    expect(fs.lstatSync(paths.linkPath).isSymbolicLink()).toBe(true);
    expect(resolveSymlinkTarget(paths.linkPath)).toBe(paths.sourcePath);

    const marker = readOwnershipMarker(paths.markerPath);
    expect(marker?.linkPath).toBe(paths.linkPath);
    expect(marker?.sourcePath).toBe(paths.sourcePath);

    teardownHeroStudioAssetLink(paths);
    expect(fs.existsSync(paths.linkPath)).toBe(false);
    expect(fs.existsSync(paths.markerPath)).toBe(false);
    expect(fs.existsSync(paths.sourcePath)).toBe(true);
  });

  it("reuses a correct pre-existing symlink without writing a marker", () => {
    const { repoRoot, paths } = makeFixture();
    fixtures.push(repoRoot);
    fs.mkdirSync(path.dirname(paths.linkPath), { recursive: true });
    fs.symlinkSync(paths.sourcePath, paths.linkPath, "dir");

    expect(ensureHeroStudioAssetLink(paths)).toBe("reused");
    expect(fs.existsSync(paths.markerPath)).toBe(false);

    teardownHeroStudioAssetLink(paths);
    expect(fs.lstatSync(paths.linkPath).isSymbolicLink()).toBe(true);
  });

  it("refuses a symlink with the wrong target", () => {
    const { repoRoot, paths } = makeFixture();
    fixtures.push(repoRoot);
    const wrongSource = path.join(repoRoot, "other");
    fs.mkdirSync(wrongSource, { recursive: true });
    fs.mkdirSync(path.dirname(paths.linkPath), { recursive: true });
    fs.symlinkSync(wrongSource, paths.linkPath, "dir");

    expect(() => ensureHeroStudioAssetLink(paths)).toThrow(/Refusing to replace/);
    expect(fs.existsSync(paths.markerPath)).toBe(false);
  });

  it("clears a stale marker without unlinking a foreign symlink", () => {
    const { repoRoot, paths } = makeFixture();
    fixtures.push(repoRoot);
    const foreign = path.join(repoRoot, "foreign-hero");
    fs.mkdirSync(foreign, { recursive: true });
    fs.mkdirSync(path.dirname(paths.linkPath), { recursive: true });
    fs.symlinkSync(foreign, paths.linkPath, "dir");
    fs.writeFileSync(
      paths.markerPath,
      `${JSON.stringify({ v: 1, linkPath: paths.linkPath, sourcePath: paths.sourcePath })}\n`,
      "utf8",
    );

    teardownHeroStudioAssetLink(paths);
    expect(fs.existsSync(paths.markerPath)).toBe(false);
    expect(fs.lstatSync(paths.linkPath).isSymbolicLink()).toBe(true);
    expect(fs.readlinkSync(paths.linkPath)).toBe(foreign);
  });
});
