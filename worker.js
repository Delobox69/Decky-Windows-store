// Cloudflare Worker for Decky Windows Store.
const UPSTREAM = "https://delobox69.github.io/Decky-Windows-store/plugins.json";

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
  "Access-Control-Allow-Headers": "*",
  "Access-Control-Max-Age": "86400",
  "Vary": "Origin"
};

function jsonResponse(data, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      ...CORS,
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      ...extraHeaders
    }
  });
}

function versionsMap(plugins) {
  const result = {};
  for (const plugin of plugins) {
    const newest = plugin.versions && plugin.versions[0];
    if (newest && plugin.name) {
      result[plugin.name] = [newest.name, newest.hash, newest.artifact];
    }
  }
  return result;
}

export default {
  async fetch(request) {
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: CORS });
    }

    if (request.method !== "GET" && request.method !== "HEAD") {
      return jsonResponse({ error: "Method not allowed" }, 405);
    }

    try {
      const upstream = await fetch(UPSTREAM, {
        method: "GET",
        headers: { "Accept": "application/json" },
        redirect: "follow"
      });

      if (!upstream.ok) {
        console.error("Catalog upstream HTTP error:", upstream.status, upstream.statusText);
        return jsonResponse({
          error: "Store catalog unavailable",
          upstream_status: upstream.status
        }, 502);
      }

      const raw = await upstream.text();
      let plugins;

      try {
        plugins = JSON.parse(raw);
      } catch (error) {
        console.error("Catalog JSON parse error:", String(error), "Body:", raw.slice(0, 300));
        return jsonResponse({ error: "GitHub Pages did not return valid JSON" }, 502);
      }

      if (!Array.isArray(plugins)) {
        console.error("Catalog format error: expected an array");
        return jsonResponse({ error: "Catalog format is invalid; expected a JSON array" }, 502);
      }

      const url = new URL(request.url);
      const isVersions = url.pathname.endsWith("/versions") || url.pathname.endsWith("/versions/");
      const output = isVersions ? versionsMap(plugins) : plugins;

      if (request.method === "HEAD") {
        return new Response(null, {
          status: 200,
          headers: { ...CORS, "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" }
        });
      }

      return jsonResponse(output);
    } catch (error) {
      console.error("Decky Windows Store Worker exception:", error && error.stack ? error.stack : String(error));
      return jsonResponse({
        error: "Worker could not retrieve or process the catalog",
        detail: String(error)
      }, 502);
    }
  }
};
