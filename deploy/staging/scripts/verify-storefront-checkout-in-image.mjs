/**
 * Runs inside the Storefront production image via `node` (not POSIX sh).
 * Fail-closed checkout acquisition bake verification.
 */
import fs from "node:fs";
import path from "node:path";

const CHUNKS_DIR = "/app/.next/static/chunks";

function listJsFiles(dir) {
  const out = [];
  if (!fs.existsSync(dir)) {
    return out;
  }
  for (const name of fs.readdirSync(dir)) {
    const full = path.join(dir, name);
    const st = fs.statSync(full);
    if (st.isDirectory()) {
      out.push(...listJsFiles(full));
    } else if (name.endsWith(".js")) {
      out.push(full);
    }
  }
  return out;
}

const files = listJsFiles(CHUNKS_DIR);
if (files.length === 0) {
  console.error("VERIFY=FAIL no readable .js chunks under " + CHUNKS_DIR);
  process.exit(1);
}

let combined = "";
for (const file of files) {
  combined += fs.readFileSync(file, "utf8");
}

const enabledPatterns = [
  /NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION[^\n]{0,48}\btrue\b/,
  /CHECKOUT_SEND_ACQUISITION\s*:\s*true\b/,
  /CHECKOUT_SEND_ACQUISITION\s*=\s*true\b/,
];

for (const re of enabledPatterns) {
  if (re.test(combined)) {
    console.error("VERIFY=FAIL checkout acquisition appears enabled in client bundle");
    process.exit(1);
  }
}

if (!/CHECKOUT_SEND_ACQUISITION/.test(combined)) {
  console.error("VERIFY=FAIL checkout env symbol missing from client bundle (unreadable build?)");
  process.exit(1);
}

const disabledEvidence =
  /CHECKOUT_SEND_ACQUISITION[^\n]{0,24}!1/.test(combined) ||
  /CHECKOUT_SEND_ACQUISITION[^\n]{0,24}!0/.test(combined) ||
  /CHECKOUT_SEND_ACQUISITION[^\n]{0,24}false/.test(combined);

if (!disabledEvidence) {
  console.error("VERIFY=FAIL cannot confirm CHECKOUT_SEND_ACQUISITION is false in bundle");
  process.exit(1);
}

console.log("VERIFY=OK checkout_acquisition_disabled_in_image");
