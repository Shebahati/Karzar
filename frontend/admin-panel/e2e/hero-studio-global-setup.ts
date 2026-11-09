import fs from "node:fs";
import path from "node:path";

/**
 * Test-only: symlink Storefront reborn-5 hero assets into Admin public so mock
 * preview thumbs and stage images resolve during Playwright (no prod change).
 */
export default async function globalSetup() {
  const adminRoot = path.resolve(__dirname, "..");
  const repoRoot = path.resolve(adminRoot, "../..");
  const linkPath = path.join(adminRoot, "public/images/hero/reborn-5");
  const sourcePath = path.join(repoRoot, "frontend/Storefront/public/images/hero/reborn-5");

  if (!fs.existsSync(sourcePath)) {
    throw new Error(`Hero asset source missing: ${sourcePath}`);
  }

  fs.mkdirSync(path.dirname(linkPath), { recursive: true });

  try {
    const stat = fs.lstatSync(linkPath);
    if (stat.isSymbolicLink()) {
      const target = fs.readlinkSync(linkPath);
      if (path.resolve(path.dirname(linkPath), target) === sourcePath) {
        return;
      }
      fs.unlinkSync(linkPath);
    } else if (stat.isDirectory()) {
      return;
    } else {
      fs.unlinkSync(linkPath);
    }
  } catch (err) {
    if ((err as NodeJS.ErrnoException).code !== "ENOENT") {
      throw err;
    }
  }

  fs.symlinkSync(sourcePath, linkPath, "dir");
}
