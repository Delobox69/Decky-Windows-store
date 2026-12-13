#!/usr/bin/env python3
"""Build a Decky custom-store plugins.json from upstream GitHub releases.

Only stable GitHub releases with a ZIP asset containing plugin.json are listed.
The newest release is first (Decky uses versions[0] for update checks).
"""
import hashlib
import io
import json
import os
import re
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CATALOG = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
OUTPUT = ROOT / "site" / "plugins.json"
API = "https://api.github.com"
TOKEN = os.environ.get("GITHUB_TOKEN", "")

def request(url, binary=False):
    headers = {"User-Agent": "Decky-Windows-Store/1.0"}
    if TOKEN and "api.github.com" in url:
        headers["Authorization"] = "Bearer " + TOKEN
    if "api.github.com" in url:
        headers["Accept"] = "application/vnd.github+json"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=90) as response:
        return response.read() if binary else json.loads(response.read().decode("utf-8"))

def sha256_asset(asset):
    digest = asset.get("digest") or ""
    if digest.startswith("sha256:"):
        return digest.split(":", 1)[1]
    data = request(asset["browser_download_url"], binary=True)
    return hashlib.sha256(data).hexdigest()

def semver_key(tag):
    parts = re.findall(r"\d+", tag)
    return tuple(int(x) for x in parts[:4]) if parts else (0,)

def zip_manifest(asset_url):
    data = request(asset_url, binary=True)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        candidates = [n for n in archive.namelist()
                      if n.replace("\\\\", "/").split("/")[-1].lower() == "plugin.json"]
        if not candidates:
            raise ValueError("ZIP has no plugin.json")
        # Prefer the shallowest plugin.json in the archive.
        name = sorted(candidates, key=lambda n: (n.count("/"), len(n)))[0]
        return json.loads(archive.read(name).decode("utf-8-sig"))

def main():
    result = []
    errors = []
    for entry in CATALOG["plugins"]:
        repo = entry["repository"]
        print("Checking", repo, flush=True)
        releases = request(f"{API}/repos/{repo}/releases?per_page=100")
        stable = [r for r in releases if not r.get("draft") and not r.get("prerelease")]
        stable.sort(key=lambda r: (semver_key(r.get("tag_name", "")), r.get("published_at") or ""), reverse=True)

        versions = []
        plugin_manifest = None
        for release in stable:
            zip_assets = [a for a in release.get("assets", [])
                          if a.get("name", "").lower().endswith(".zip")]
            if not zip_assets:
                continue
            # Prefer a ZIP whose name includes the repository name; otherwise use the sole ZIP.
            preferred = [a for a in zip_assets if repo.split("/", 1)[1].lower() in a["name"].lower()]
            asset = (preferred or zip_assets)[0]
            try:
                if plugin_manifest is None:
                    plugin_manifest = zip_manifest(asset["browser_download_url"])
                digest = sha256_asset(asset)
                tag = release.get("tag_name", "").lstrip("vV")
                versions.append({
                    "name": tag,
                    "hash": digest,
                    "artifact": asset["browser_download_url"],
                    "created": release.get("published_at") or release.get("created_at") or ""
                })
            except Exception as exc:
                print(f"  Skipping {release.get('tag_name')}: {exc}", flush=True)

        if not versions or plugin_manifest is None:
            errors.append(f"{entry['name']} ({repo}): no valid stable ZIP release with plugin.json")
            continue

        # Keep versions ordered newest-first and limit history to the 15 newest stable releases.
        versions.sort(key=lambda v: semver_key(v["name"]), reverse=True)
        versions = versions[:15]
        publish = plugin_manifest.get("publish") or {}
        name = plugin_manifest.get("name") or entry["name"]
        if name != entry["name"]:
            print(f"  Note: upstream manifest name is {name!r} (catalog label {entry['name']!r}); using manifest name.")
        result.append({
            "id": entry["id"],
            "name": name,
            "author": plugin_manifest.get("author", ""),
            "description": publish.get("description") or plugin_manifest.get("description", ""),
            "tags": publish.get("tags") or ["utilities"],
            "image_url": publish.get("image") or "",
            "created": min((v["created"] for v in versions if v["created"]), default=""),
            "updated": versions[0]["created"],
            "downloads": 0,
            "versions": versions
        })

    if errors:
        print("\\nBuild stopped; no incomplete catalog will be published:", file=sys.stderr)
        for error in errors:
            print(" - " + error, file=sys.stderr)
        sys.exit(1)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\\n", encoding="utf-8")
    print(f"Built {len(result)} plugins into {OUTPUT}")

if __name__ == "__main__":
    main()
