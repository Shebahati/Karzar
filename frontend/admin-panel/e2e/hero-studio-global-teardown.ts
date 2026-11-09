import fs from "node:fs";
import path from "node:path";

const MARKER = ".hero-studio-e2e-reborn5-symlink";

/**
 * Removes only the symlink created by hero-studio-global-setup (marker file present).
 */
export default async function globalTeardown() {
  const adminRoot = path.resolve(__dirname, "..");
  const markerPath = path.join(adminRoot, MARKER);
  const linkPath = path.join(adminRoot, "public/images/hero/reborn-5");

  if (!fs.existsSync(markerPath)) {
    return;
  }

  try {
    const stat = fs.lstatSync(linkPath);
    if (stat.isSymbolicLink()) {
      fs.unlinkSync(linkPath);
    }
  } catch (err) {
    if ((err as NodeJS.ErrnoException).code !== "ENOENT") {
      throw err;
    }
  } finally {
    fs.unlinkSync(markerPath);
  }
}
