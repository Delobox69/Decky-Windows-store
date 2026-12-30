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

function downloadPath(url, pluginId, version) {
  return `${url.origin}/download/${encodeURIComponent(pluginId)}/${encodeURIComponent(version)}`;
}

export default {
  async fetch(request, env) {
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: CORS });
    }

    if (request.method !== "GET" && request.method !== "HEAD") {
      return jsonResponse({ error: "Method not allowed" }, 405);
    }

    try {
      const url = new URL(request.url);
      const downloadMatch = url.pathname.match(/^\/download\/(\d+)\/([^/]+)\/?$/);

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

      // Download requests are redirected to the original ZIP after incrementing
      // the plugin-wide counter. Bind a Cloudflare KV namespace as DOWNLOAD_COUNTS.
      if (downloadMatch) {
        const pluginId = Number(downloadMatch[1]);
        let versionName;
        try {
          versionName = decodeURIComponent(downloadMatch[2]);
        } catch {
          return jsonResponse({ error: "Invalid download version" }, 400);
        }

        const plugin = plugins.find(item => Number(item.id) === pluginId);
        const version = plugin && Array.isArray(plugin.versions)
          ? plugin.versions.find(item => String(item.name) === versionName)
          : null;

        if (!version || !version.artifact) {
          return jsonResponse({ error: "Plugin version not found" }, 404);
        }

        if (request.method === "GET" && env && env.DOWNLOAD_COUNTS) {
          const key = `plugin:${pluginId}`;
          const stored = Number.parseInt(await env.DOWNLOAD_COUNTS.get(key) || "0", 10);
          const count = Number.isFinite(stored) && stored >= 0 ? stored : 0;
          await env.DOWNLOAD_COUNTS.put(key, String(count + 1));
        }

        return new Response(null, {
          status: 302,
          headers: {
            ...CORS,
            "Location": version.artifact,
            "Cache-Control": "no-store"
          }
        });
      }

      const isVersions = url.pathname.endsWith("/versions") || url.pathname.endsWith("/versions/");
      let output;

      if (isVersions) {
        output = versionsMap(plugins);
      } else {
        const trackingEnabled = Boolean(env && env.DOWNLOAD_COUNTS);
        output = await Promise.all(plugins.map(async plugin => {
          const item = {
            ...plugin,
            versions: Array.isArray(plugin.versions)
              ? plugin.versions.map(version => ({ ...version }))
              : plugin.versions
          };

          if (trackingEnabled) {
            const stored = Number.parseInt(
              await env.DOWNLOAD_COUNTS.get(`plugin:${plugin.id}`) || "0",
              10
            );
            item.downloads = Number.isFinite(stored) && stored >= 0 ? stored : 0;

            if (Array.isArray(item.versions)) {
              item.versions = item.versions.map(version => ({
                ...version,
                artifact: downloadPath(url, item.id, version.name)
              }));
            }
          }

          return item;
        }));

        // Sorting is applied here because the static catalog is in build order.
        const sortBy = (url.searchParams.get("sort_by") || "name").toLowerCase();
        const direction = (url.searchParams.get("sort_direction") || "asc").toLowerCase();
        const descending = direction === "desc";

        if (sortBy === "name") {
          output.sort((a, b) => {
            const result = String(a.name || "").localeCompare(
              String(b.name || ""),
              undefined,
              { sensitivity: "base", numeric: true }
            );
            return descending ? -result : result;
          });
        } else if (sortBy === "downloads") {
          output.sort((a, b) => {
            const result = (Number(a.downloads) || 0) - (Number(b.downloads) || 0);
            if (result !== 0) return descending ? -result : result;
            return String(a.name || "").localeCompare(String(b.name || ""), undefined, {
              sensitivity: "base",
              numeric: true
            });
          });
        } else if (sortBy === "date") {
          output.sort((a, b) => {
            const result = String(a.updated || a.created || "").localeCompare(
              String(b.updated || b.created || "")
            );
            if (result !== 0) return descending ? -result : result;
            return String(a.name || "").localeCompare(String(b.name || ""), undefined, {
              sensitivity: "base",
              numeric: true
            });
          });
        }
      }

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
