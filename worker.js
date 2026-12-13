// Cloudflare Worker for Decky Windows Store.
// Decky sends X-Decky-Version, so this worker answers the CORS preflight
// and exposes the update endpoint expected by current Decky Loader versions.
const UPSTREAM = "https://delobox69.github.io/Decky-Windows-store/plugins.json";
const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
  "Access-Control-Allow-Headers": "X-Decky-Version",
  "Access-Control-Max-Age": "600"
};

function versionsMap(plugins) {
  const result = {};
  for (const plugin of plugins) {
    const newest = plugin.versions && plugin.versions[0];
    if (newest) result[plugin.name] = [newest.name, newest.hash, newest.artifact];
  }
  return result;
}

export default {
  async fetch(request) {
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
    if (request.method !== "GET" && request.method !== "HEAD") {
      return new Response("Method not allowed", { status: 405, headers: CORS });
    }

    const upstream = await fetch(UPSTREAM, { cf: { cacheTtl: 60 } });
    if (!upstream.ok) return new Response("Store catalog unavailable", { status: 502, headers: CORS });

    const url = new URL(request.url);
    const plugins = await upstream.json();
    const headers = { ...CORS, "Content-Type": "application/json; charset=utf-8" };

    if (url.pathname.replace(/\/+$/, "").endsWith("/versions")) {
      return new Response(JSON.stringify(versionsMap(plugins)), { status: 200, headers });
    }
    return new Response(JSON.stringify(plugins), { status: 200, headers });
  }
};
