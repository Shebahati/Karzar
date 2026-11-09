import fs from "node:fs";
import path from "node:path";

const MARKER = ".hero-studio-e2e-reborn5-symlink";

function resolveSymlinkTarget(linkPath: string): string {
  const target = fs.readlinkSync(linkPath);
  return path.resolve(path.dirname(linkPath), target);
}

/**
 * Test-only: symlink Storefront reborn-5 hero assets into Admin public so mock
 * preview thumbs and stage images resolve during Playwright (no prod change).
 * Never unlinks or overwrites unrelated directories/files.
 */
export default async function globalSetup() {
  const adminRoot = path.resolve(__dirname, "..");
  const repoRoot = path.resolve(adminRoot, "../..");
  const linkPath = path.join(adminRoot, "public/images/hero/reborn-5");
  const sourcePath = path.join(repoRoot, "frontend/Storefront/public/images/hero/reborn-5");
  const markerPath = path.join(adminRoot, MARKER);

  if (!fs.existsSync(sourcePath)) {
    throw new Error(`Hero asset source missing: ${sourcePath}`);
  }

  fs.mkdirSync(path.dirname(linkPath), { recursive: true });

  let stat: fs.Stats | null = null;
  try {
    stat = fs.lstatSync(linkPath);
  } catch (err) {
    if ((err as NodeJS.ErrnoException).code !== "ENOENT") {
      throw err;
    }
  }

  if (stat) {
    if (stat.isSymbolicLink()) {
      const resolved = resolveSymlinkTarget(linkPath);
      if (resolved === sourcePath) {
        fs.writeFileSync(markerPath, `${linkPath}\n`, "utf8");
        return;
      }
      throw new Error(
        `Refusing to replace existing symlink at ${linkPath} (points to ${resolved}, expected ${sourcePath})`,
      );
    }
    if (stat.isDirectory()) {
      throw new Error(
        `Refusing to map hero assets: ${linkPath} is an existing directory (not created by Hero Studio E2E)`,
      );
    }
    throw new Error(
      `Refusing to map hero assets: ${linkPath} already exists and is not a symlink to the test source`,
    );
  }

  fs.symlinkSync(sourcePath, linkPath, "dir");
  fs.writeFileSync(markerPath, `${linkPath}\n`, "utf8");
}
