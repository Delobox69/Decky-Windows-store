#!/usr/bin/env python3
"""Build the Decky Windows Store catalog from upstream plugin packages.

Release ZIPs are selected by exact filename or a per-repository regular expression.
SteamGridDB currently has no published GitHub releases, so its upstream source is
built using the same bundle layout as the developer's release workflow.
"""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CATALOG = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
SITE = ROOT / "site"
OUTPUT = SITE / "plugins.json"
ARTIFACTS = SITE / "artifacts"
API = "https://api.github.com"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
VERSION_RE = re.compile(r"\d+\.\d+(?:\.\d+)?(?:[-+][0-9A-Za-z.-]+)?")
PAGE_BASE = "https://delobox69.github.io/Decky-Windows-store"


def request(url, binary=False):
    headers = {"User-Agent": "Decky-Windows-Store/1.0"}
    if TOKEN and "api.github.com" in url:
        headers["Authorization"] = "Bearer " + TOKEN
    if "api.github.com" in url:
        headers["Accept"] = "application/vnd.github+json"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=120) as response:
        data = response.read()
    return data if binary else json.loads(data.decode("utf-8"))


def version_from_tag(tag):
    """Return a semantic version from a release tag, or None for moving aliases.

    Some upstream projects publish historical aliases such as 'latest'. Those
    tags are not valid Decky versions and must not abort the whole catalog.
    """
    match = VERSION_RE.search(str(tag or ""))
    return match.group(0) if match else None


def version_key(version):
    match = re.match(r"^(\d+)\.(\d+)(?:\.(\d+))?(.*)$", version)
    if not match:
        return (0, 0, 0, "")
    suffix = match.group(4) or ""
    # Stable versions sort above prerelease suffixes with the same numeric parts.
    return (int(match.group(1)), int(match.group(2)), int(match.group(3) or 0), 1 if not suffix else 0, suffix)


def zip_manifest(data, source):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            candidates = [
                name for name in archive.namelist()
                if name.replace("\\", "/").split("/")[-1].lower() == "plugin.json"
            ]
            if not candidates:
                raise ValueError("package ZIP does not contain plugin.json")
            name = min(candidates, key=lambda item: (item.count("/"), len(item)))
            return json.loads(archive.read(name).decode("utf-8-sig"))
    except zipfile.BadZipFile as exc:
        raise ValueError(f"invalid ZIP package from {source}") from exc


def zip_package_version(data, source):
    """Read the exact installed plugin version from package.json inside a ZIP."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            candidates = [
                name for name in archive.namelist()
                if name.replace("\\\\", "/").split("/")[-1].lower() == "package.json"
            ]
            if not candidates:
                return None
            # Prefer package.json at the same directory depth as the plugin manifest.
            name = min(candidates, key=lambda item: (item.count("/"), len(item)))
            package = json.loads(archive.read(name).decode("utf-8-sig"))
            version = str(package.get("version") or "").strip()
            if version and version_from_tag(version) == version:
                return version
            print(f"  WARNING: {source} has no valid package.json version", flush=True)
            return None
    except (zipfile.BadZipFile, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"could not read package.json from {source}: {exc}") from exc


def select_asset(release, entry):
    assets = [asset for asset in release.get("assets", []) if asset.get("name", "").lower().endswith(".zip")]
    if entry.get("asset_name"):
        assets = [asset for asset in assets if asset.get("name") == entry["asset_name"]]
    elif entry.get("asset_regex"):
        pattern = re.compile(entry["asset_regex"], re.IGNORECASE)
        assets = [asset for asset in assets if pattern.fullmatch(asset.get("name", ""))]
    if len(assets) > 1:
        raise ValueError(
            f"{entry['repository']} {release.get('tag_name')}: multiple ZIPs match; "
            "set asset_name or a narrower asset_regex"
        )
    return assets[0] if assets else None


def release_versions(entry):
    repo = entry["repository"]
    releases = request(f"{API}/repos/{repo}/releases?per_page=100")
    stable = [
        release for release in releases
        if not release.get("draft") and not release.get("prerelease")
    ]
    stable.sort(
        key=lambda release: (
            version_key(version_from_tag(release.get("tag_name", "")) or "0.0.0"),
            release.get("published_at") or ""
        ),
        reverse=True
    )

    versions = []
    newest_manifest = None
    for release in stable:
        asset = select_asset(release, entry)
        if asset is None:
            continue
        version = version_from_tag(release.get("tag_name", ""))
        if version is not None and entry.get("max_version") is not None:
            if version_key(version) > version_key(str(entry["max_version"])):
                print(
                    f"  Skipping {version} for {repo}: above configured stable version "
                    f"{entry['max_version']}",
                    flush=True
                )
                continue
        if version is not None and entry.get("max_version_major") is not None:
            if int(version.split(".", 1)[0]) > int(entry["max_version_major"]):
                print(
                    f"  Skipping {version} for {repo}: above configured stable major "
                    f"{entry['max_version_major']}",
                    flush=True
                )
                continue
        if version is None:
            # Ignore non-version tags such as PlayCount's old 'latest' alias.
            # A proper numbered release (for example playcount-decky-v1.7)
            # is listed separately and remains the update target.
            print(
                f"  Skipping non-versioned release tag {release.get('tag_name')!r} "
                f"for {repo}",
                flush=True
            )
            continue

        # Decky compares the installed version with versions[].name using an
        # exact string match. The plugin.json inside the ZIP is authoritative;
        # release tags are not guaranteed to use the same version string.
        data = request(asset["browser_download_url"], binary=True)
        digest = hashlib.sha256(data).hexdigest()
        expected_digest = (asset.get("digest") or "").removeprefix("sha256:")
        if expected_digest and expected_digest != digest:
            raise ValueError(f"GitHub digest mismatch for {asset['browser_download_url']}")

        package_manifest = zip_manifest(data, asset["browser_download_url"])
        # Decky reads the installed version from package.json, not plugin.json.
        # Publish that exact string so its installed-version lookup succeeds.
        package_version = zip_package_version(data, asset["browser_download_url"])
        if not package_version:
            package_version = version
        if newest_manifest is None:
            newest_manifest = package_manifest

        if any(item["name"] == package_version for item in versions):
            print(f"  Skipping duplicate package version {package_version} for {repo}", flush=True)
            continue

        if package_version != version:
            print(
                f"  Using plugin.json version {package_version} instead of release tag {version} "
                f"for {repo}",
                flush=True
            )

        versions.append({
            "name": package_version,
            "hash": digest,
            "artifact": asset["browser_download_url"],
            "created": release.get("published_at") or release.get("created_at") or "",
            "downloads": asset.get("download_count", 0)
        })
        if len(versions) >= int(entry.get("max_versions", 10)):
            break

    return versions, newest_manifest


def copy_tree_contents(source, destination):
    if not source.exists():
        return
    shutil.copytree(source, destination, dirs_exist_ok=True)


def build_cssloader_from_source(entry):
    """Build CSS Loader from upstream main when its latest plugin.json is newer than releases."""
    repo = entry["repository"]
    ref = entry.get("source_ref", "main")
    with tempfile.TemporaryDirectory(prefix="decky-cssloader-") as temp:
        checkout = Path(temp) / "upstream"
        subprocess.run(
            ["git", "clone", "--depth", "1", "--branch", ref,
             f"https://github.com/{repo}.git", str(checkout)],
            check=True
        )
        subprocess.run(["pnpm", "install", "--frozen-lockfile"], cwd=checkout, check=True)
        subprocess.run(["pnpm", "build"], cwd=checkout, check=True)

        package = json.loads((checkout / "package.json").read_text(encoding="utf-8"))
        version = str(package.get("version", "")).strip()
        if not version or version_from_tag(version) != version:
            raise ValueError(f"CSS Loader source has an invalid package version: {version!r}")

        manifest_path = checkout / "plugin.json"
        if not manifest_path.is_file():
            raise FileNotFoundError("CSS Loader source is missing plugin.json")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        dist = checkout / "dist"
        if not dist.is_dir() or not any(dist.iterdir()):
            raise RuntimeError("CSS Loader frontend build did not produce dist files")

        bundle_root = Path(temp) / "bundle"
        plugin_root = bundle_root / "SDH-CssLoader"
        plugin_root.mkdir(parents=True)

        # Reproduce the upstream Decky release workflow exactly:
        # copy every top-level Python and JSON file, LICENSE, README.md and dist/.
        # In particular, package.json is part of the official installable ZIP.
        for pattern in ("*.py", "*.json"):
            for source in checkout.glob(pattern):
                shutil.copy2(source, plugin_root / source.name)

        for filename in ("README.md", "LICENSE"):
            source = checkout / filename
            if source.is_file():
                shutil.copy2(source, plugin_root / filename)

        source_dist = checkout / "dist"
        if not source_dist.is_dir() or not any(source_dist.iterdir()):
            raise RuntimeError("CSS Loader frontend build did not produce dist files")
        shutil.copytree(source_dist, plugin_root / "dist")

        for required in ("main.py", "plugin.json", "package.json", "dist/index.js"):
            if not (plugin_root / required).is_file():
                raise RuntimeError(f"CSS Loader package is missing {required}")

        ARTIFACTS.mkdir(parents=True, exist_ok=True)
        filename = f"CSSLoader-{version}.zip"
        output_zip = ARTIFACTS / filename
        with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for file in sorted(plugin_root.rglob("*")):
                if file.is_file():
                    archive.write(file, file.relative_to(bundle_root).as_posix())

        data = output_zip.read_bytes()
        packaged_manifest = zip_manifest(data, str(output_zip))
        return [{
            "name": version,
            "hash": hashlib.sha256(data).hexdigest(),
            "artifact": f"{PAGE_BASE}/artifacts/{filename}",
            "created": datetime.now(timezone.utc).isoformat(),
            "downloads": 0
        }], packaged_manifest


def build_steamgriddb_from_source(entry):
    """Reproduce SteamGridDB's own release bundle from its current main branch."""
    repo = entry["repository"]
    ref = entry.get("source_ref", "main")
    with tempfile.TemporaryDirectory(prefix="decky-sgdb-") as temp:
        checkout = Path(temp) / "upstream"
        subprocess.run(
            ["git", "clone", "--depth", "1", "--branch", ref,
             f"https://github.com/{repo}.git", str(checkout)],
            check=True
        )

        # SteamGridDB's repo can contain a pnpm-workspace.yaml without a packages field,
        # which causes pnpm install to abort with ERR_PNPM_INVALID_WORKSPACE_CONFIGURATION.
        ws_file = checkout / "pnpm-workspace.yaml"
        if ws_file.exists() and "packages:" not in ws_file.read_text(encoding="utf-8"):
            ws_file.unlink()
        subprocess.run(["pnpm", "install", "--frozen-lockfile", "--ignore-workspace"], cwd=checkout, check=True)
        subprocess.run(["pnpm", "build"], cwd=checkout, check=True)

        manifest = json.loads((checkout / "plugin.json").read_text(encoding="utf-8"))
        package = json.loads((checkout / "package.json").read_text(encoding="utf-8"))
        version = str(package["version"])
        bundle_root = Path(temp) / "bundle"
        plugin_root = bundle_root / "DeckySteamGridDB"
        plugin_root.mkdir(parents=True)

        required_files = ["plugin.json", "package.json", "main.py", "README.md", "LICENSE"]
        for filename in required_files:
            source = checkout / filename
            if not source.is_file():
                raise FileNotFoundError(f"SteamGridDB upstream build is missing {filename}")
            shutil.copy2(source, plugin_root / filename)

        # Match the upstream release workflow: copy defaults contents directly into the plugin root.
        # This is required for main.py to import py_modules.vdf on Windows.
        copy_tree_contents(checkout / "defaults", plugin_root)
        copy_tree_contents(checkout / "dist", plugin_root / "dist")
        if not (plugin_root / "dist" / "index.js").is_file():
            raise RuntimeError("SteamGridDB frontend build did not produce dist/index.js")
        if not (plugin_root / "py_modules" / "vdf" / "__init__.py").is_file():
            raise RuntimeError("SteamGridDB Windows backend is missing py_modules/vdf")

        ARTIFACTS.mkdir(parents=True, exist_ok=True)
        filename = f"SteamGridDB-{version}.zip"
        output_zip = ARTIFACTS / filename
        with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for file in sorted(plugin_root.rglob("*")):
                if file.is_file():
                    archive.write(file, file.relative_to(bundle_root).as_posix())

        data = output_zip.read_bytes()
        # Inspect the exact package that will be served, not only the source manifest.
        packaged_manifest = zip_manifest(data, str(output_zip))
        return [{
            "name": version,
            "hash": hashlib.sha256(data).hexdigest(),
            "artifact": f"{PAGE_BASE}/artifacts/{filename}",
            "created": datetime.now(timezone.utc).isoformat(),
            "downloads": 0
        }], packaged_manifest


def build_playtime_windows_compatible(entry):
    """Build PlayTime from its stable source and guard the panel against storage failures."""
    repo = entry["repository"]
    ref = entry.get("source_ref", "v3.3.2")
    with tempfile.TemporaryDirectory(prefix="decky-playtime-") as temp:
        checkout = Path(temp) / "upstream"
        subprocess.run(
            ["git", "clone", "--depth", "1", "--branch", ref,
             f"https://github.com/{repo}.git", str(checkout)],
            check=True
        )

        # If SteamClient.Storage is unavailable or rejects a read on Windows,
        # the upstream LocatorProvider never leaves its empty loading div.
        locator_path = checkout / "src" / "locator.tsx"
        locator = locator_path.read_text(encoding="utf-8")
        old = """\t\tdeps.settings.get().then((it) => {
\t\t\tsetCurrentSettings(it);
\t\t\tsetIsLoaded(true);
\t\t});"""
        new = """\t\tdeps.settings.get()
\t\t\t.then((it) => {
\t\t\t\tsetCurrentSettings(it);
\t\t\t\tsetIsLoaded(true);
\t\t\t})
\t\t\t.catch((error: unknown) => {
\t\t\t\tconsole.error("[PlayTime] Unable to load settings; using defaults", error);
\t\t\t\tsetCurrentSettings(DEFAULTS);
\t\t\t\tsetIsLoaded(true);
\t\t\t});"""
        if old not in locator:
            raise RuntimeError("PlayTime LocatorProvider settings-loading code changed; refusing an unsafe patch")
        locator_path.write_text(locator.replace(old, new, 1), encoding="utf-8")

        # PlayTime v3.3.2 uses a lockfile format newer than the store's pnpm 8.
        pnpm = ["npx", "--yes", "pnpm@12.29.0"]
        subprocess.run(pnpm + ["install", "--frozen-lockfile"], cwd=checkout, check=True)
        subprocess.run(pnpm + ["build"], cwd=checkout, check=True)

        package = json.loads((checkout / "package.json").read_text(encoding="utf-8"))
        version = str(package.get("version", "")).strip()
        if not version or version_from_tag(version) != version:
            raise ValueError(f"PlayTime source has an invalid package version: {version!r}")

        plugin_root = Path(temp) / "bundle" / "SDH-PlayTime"
        plugin_root.mkdir(parents=True)
        for filename in ("main.py", "plugin.json", "package.json", "README.md", "LICENSE"):
            source = checkout / filename
            if source.is_file():
                shutil.copy2(source, plugin_root / filename)

        for directory in ("py_modules", "dist", "assets"):
            source = checkout / directory
            if source.is_dir():
                shutil.copytree(source, plugin_root / directory)

        for filename in ("requirements.txt",):
            source = checkout / filename
            if source.is_file():
                shutil.copy2(source, plugin_root / filename)

        required = ("main.py", "plugin.json", "dist/index.js", "py_modules/db/dao.py")
        for filename in required:
            if not (plugin_root / filename).is_file():
                raise RuntimeError(f"PlayTime package is missing {filename}")

        ARTIFACTS.mkdir(parents=True, exist_ok=True)
        filename = f"PlayTime-{version}-windows.zip"
        output_zip = ARTIFACTS / filename
        bundle_root = plugin_root.parent
        with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for file in sorted(plugin_root.rglob("*")):
                if file.is_file():
                    archive.write(file, file.relative_to(bundle_root).as_posix())

        data = output_zip.read_bytes()
        packaged_manifest = zip_manifest(data, str(output_zip))
        return [{
            "name": version,
            "hash": hashlib.sha256(data).hexdigest(),
            "artifact": f"{PAGE_BASE}/artifacts/{filename}",
            "created": datetime.now(timezone.utc).isoformat(),
            "downloads": 0
        }], packaged_manifest


def direct_download_versions(entry):
    """Build one or more store versions from user-supplied direct ZIP URLs."""
    configured = entry.get("download_versions")
    if configured is None:
        configured = [{
            "version": entry.get("version"),
            "download_url": entry.get("download_url"),
            "created": entry.get("created", ""),
            "downloads": entry.get("downloads", 0),
        }]
    if not isinstance(configured, list) or not configured:
        raise ValueError("download_versions must be a non-empty list")

    versions = []
    manifests = {}
    for item in configured:
        if not isinstance(item, dict):
            raise ValueError("each download_versions item must be an object")
        url = str(item.get("download_url") or "").strip()
        declared_version = str(item.get("version") or "").strip()
        if not url or not declared_version:
            raise ValueError("each direct download version requires version and download_url")

        data = request(url, binary=True)
        manifest = zip_manifest(data, url)
        package_version = zip_package_version(data, url)
        if not package_version:
            raise ValueError(f"{url} has no valid package.json version")
        if package_version != declared_version:
            raise ValueError(
                f"{entry['name']}: declared version {declared_version!r} "
                f"does not match package.json version {package_version!r} in {url}"
            )
        if any(version["name"] == package_version for version in versions):
            raise ValueError(f"{entry['name']}: duplicate package version {package_version}")

        safe_version = re.sub(r"[^0-9A-Za-z._-]+", "-", package_version).strip("-") or "latest"
        filename = f"{int(entry['id'])}-{safe_version}.zip"
        ARTIFACTS.mkdir(parents=True, exist_ok=True)
        (ARTIFACTS / filename).write_bytes(data)
        versions.append({
            "name": package_version,
            "hash": hashlib.sha256(data).hexdigest(),
            "artifact": f"{PAGE_BASE}/artifacts/{filename}",
            "created": str(item.get("created") or ""),
            "downloads": int(item.get("downloads", 0)),
        })
        manifests[package_version] = manifest

    versions.sort(key=lambda version: version_key(version["name"]), reverse=True)
    return versions, manifests[versions[0]["name"]]


def make_store_entry(entry, versions, manifest):
    if not versions or not manifest:
        raise ValueError(f"{entry['name']}: no valid installable package was produced")
    publish = manifest.get("publish") if isinstance(manifest.get("publish"), dict) else {}
    plugin_name = str(entry.get("name") or manifest.get("name") or "Unnamed plugin")
    versions.sort(key=lambda version: version_key(version["name"]), reverse=True)
    return {
        "id": int(entry["id"]),
        "name": plugin_name,
        "author": str(entry.get("author") or manifest.get("author") or entry.get("repository", "").split("/")[0] or "Unknown"),
        "description": str(entry.get("description") or publish.get("description") or manifest.get("description") or entry.get("name", "Plugin")),
        "tags": publish.get("tags") if isinstance(publish.get("tags"), list) else ["utilities"],
        "image_url": str(entry.get("image_url") or publish.get("image") or ""),
        "created": min((version["created"] for version in versions if version["created"]), default=""),
        "updated": versions[0]["created"],
        "downloads": sum(int(version.get("downloads", 0)) for version in versions),
        "versions": [
            {key: value for key, value in version.items() if key in ("name", "hash", "artifact", "created")}
            for version in versions
        ]
    }


def main():
    if ARTIFACTS.exists():
        shutil.rmtree(ARTIFACTS)
    ARTIFACTS.mkdir(parents=True, exist_ok=True)

    store = []
    errors = []
    for entry in CATALOG["plugins"]:
        repo = entry.get("repository", "direct URL")
        print(f"Checking {entry['name']} ({repo})", flush=True)
        try:
            if entry.get("download_url"):
                versions, manifest = direct_download_versions(entry)
            else:
                if not entry.get("repository"):
                    raise ValueError("entry requires repository or download_url")
                versions, manifest = release_versions(entry)

            # CSS Loader sometimes updates package.json on main before publishing
            # a matching GitHub Release. Build that exact upstream source package,
            # then retain older numbered GitHub releases for downgrade support.
            if entry.get("build_cssloader_from_source"):
                source_versions, source_manifest = build_cssloader_from_source(entry)
                source_version = source_versions[0]["name"]
                older_versions = [
                    version for version in versions
                    if version_key(version["name"]) < version_key(source_version)
                ]
                if not versions or version_key(source_version) > version_key(versions[0]["name"]):
                    versions = source_versions + older_versions
                    versions = versions[:int(entry.get("max_versions", 10))]
                    manifest = source_manifest

            # PlayTime's upstream panel can remain blank if settings storage rejects a read.
            # Build the stable release with a defensive fallback to default settings.
            if entry.get("build_playtime_windows_compatible"):
                source_versions, source_manifest = build_playtime_windows_compatible(entry)
                source_version = source_versions[0]["name"]
                older_versions = [
                    version for version in versions
                    if version_key(version["name"]) < version_key(source_version)
                ]
                versions = (source_versions + older_versions)[:int(entry.get("max_versions", 10))]
                manifest = source_manifest

            # SteamGridDB has no published releases at present. Build its package
            # from upstream source using the same files and layout as its release job.
            if not versions and entry.get("build_from_source"):
                versions, manifest = build_steamgriddb_from_source(entry)
            if not versions:
                raise ValueError("no stable ZIP release matched the configured package selector")
            store.append(make_store_entry(entry, versions, manifest))
            print(f"  Added {store[-1]['name']} {store[-1]['versions'][0]['name']} ({len(versions)} versions)")
        except Exception as exc:
            errors.append(f"{entry['name']} ({repo}): {exc}")
            print(f"  ERROR: {exc}", file=sys.stderr)

    if errors:
        print("\nCatalog build aborted; refusing to publish an incomplete store:", file=sys.stderr)
        for error in errors:
            print(" - " + error, file=sys.stderr)
        sys.exit(1)

    # Decky matches installed plugins by plugin.json name; duplicate names are unsafe.
    names = [plugin["name"].casefold() for plugin in store]
    if len(names) != len(set(names)):
        raise ValueError("duplicate plugin names in catalog")

    SITE.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(store, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Built {len(store)} plugins into {OUTPUT}")


if __name__ == "__main__":
    main()
