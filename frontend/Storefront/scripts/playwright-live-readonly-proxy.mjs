/**
 * LOCAL E2E ONLY: CORS adapter for real READ-ONLY public Karzar API data.
 * Never forwards methods other than GET. Never forwards auth/cookie headers.
 * It is NOT a production CORS validation or production API proxy.
 */
import { createServer } from "node:http";

const HOST = "127.0.0.1";
const PORT = Number(process.env.KARZAR_LIVE_READONLY_PROXY_PORT ?? 3109);
const FRONTEND_ORIGIN = "http://127.0.0.1:3108";
const UPSTREAM = "https://api.karzartools.com";
const PUBLIC_READ_PATH = /^\/api\/v1\/(?:categories|products|brands|nav-groups|blog|hero-slides|home-merchandising)(?:\/|$)/;

const cors = {
  "access-control-allow-origin": FRONTEND_ORIGIN,
  "access-control-allow-credentials": "true",
  "access-control-allow-methods": "GET, OPTIONS",
  "access-control-allow-headers": "Content-Type, Accept, Authorization, X-Cart-Token",
  vary: "Origin",
  "cache-control": "no-store",
};

const server = createServer(async (req, res) => {
  const url = new URL(req.url ?? "/", "http://" + HOST + ":" + PORT);
  if (url.pathname === "/health" && req.method === "GET") {
    res.writeHead(200, { "content-type": "text/plain" });
    res.end("KARZAR_LIVE_READONLY_PROXY_OK");
    return;
  }

  if (req.headers.origin && req.headers.origin !== FRONTEND_ORIGIN) {
    res.writeHead(403, { "content-type": "text/plain" });
    res.end("Origin not allowed");
    return;
  }
  if (!PUBLIC_READ_PATH.test(url.pathname)) {
    res.writeHead(404, { ...cors, "content-type": "text/plain" });
    res.end("Not a public read endpoint");
    return;
  }
  if (req.method === "OPTIONS") {
    res.writeHead(204, cors);
    res.end();
    return;
  }
  if (req.method !== "GET") {
    res.writeHead(405, { ...cors, allow: "GET, OPTIONS", "content-type": "text/plain" });
    res.end("Read-only proxy: GET required");
    return;
  }

  try {
    // Deliberately forward no user Authorization, Cookie, X-Cart-Token or Origin.
    const upstream = await fetch(UPSTREAM + url.pathname + url.search, {
      method: "GET",
      headers: { accept: "application/json" },
      signal: AbortSignal.timeout(20_000),
      redirect: "error",
    });
    const body = Buffer.from(await upstream.arrayBuffer());
    res.writeHead(upstream.status, {
      ...cors,
      "content-type": upstream.headers.get("content-type") ?? "application/json",
      "content-length": String(body.length),
    });
    res.end(body);
  } catch (error) {
    res.writeHead(502, { ...cors, "content-type": "application/json" });
    res.end(JSON.stringify({ error: "UPSTREAM_GET_FAILED", detail: String(error) }));
  }
});

server.listen(PORT, HOST, () => {
  process.stdout.write("READ_ONLY_API_PROXY http://" + HOST + ":" + PORT + "\n");
});