#!/usr/bin/env node
/**
 * Read-only: verify production storefront image omits checkout acquisition (P574 / pre-attribution API).
 * Usage: node verify-storefront-checkout-in-image.mjs <image-ref>
 * Requires: docker, network isolation via --network none on inner run.
 */
import { execFileSync } from "node:child_process";

const image = process.argv[2];
if (!image) {
  console.error("usage: node verify-storefront-checkout-in-image.mjs <docker-image-ref>");
  process.exit(2);
}

const script = `
set -e
test -d /app/.next/static/chunks
grep -q 'CHECKOUT_SEND_ACQUISITION:!1' /app/.next/static/chunks/*.js
grep -q 'if(!O.f.CHECKOUT_SEND_ACQUISITION)return{}' /app/.next/static/chunks/*.js
echo STOREFRONT_CHECKOUT_ACQUISITION_OMIT=OK
`;

const out = execFileSync(
  "docker",
  ["run", "--rm", "--network", "none", "--entrypoint", "sh", image, "-c", script],
  { encoding: "utf8" },
).trim();

console.log(out);
if (!out.includes("STOREFRONT_CHECKOUT_ACQUISITION_OMIT=OK")) {
  process.exit(1);
}
