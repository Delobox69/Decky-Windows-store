# Decky Windows Store

A curated custom store for Decky Loader on Windows 10/11.

The initial catalog contains six community plugins that have been reported working on Windows:

- CSS Loader — DeckThemes/SDH-CssLoader
- SteamGridDB — SteamGridDB/decky-steamgriddb
- ProtonDB Badges — bschelst/protondb-decky
- PlayTime — 0u73r-h34v3n/SDH-PlayTime
- TabMaster — Tormak9970/TabMaster
- PlayCount — itsOwen/playcount-decky

This is an independent community catalog, not an official Decky or Valve store. Windows compatibility can change with updates; test plugins individually and consult each upstream repository for issues.

## Publish the store

1. Open **Settings → Pages** in this repository.
2. Under **Build and deployment**, choose **GitHub Actions** as the source.
3. Run the **Build and publish store** workflow from the Actions tab, or wait for the scheduled run.
4. The custom store URL will be:

   `https://delobox69.github.io/Decky-Windows-store/store/`

5. In Decky Loader, open **Settings → General → Store channel**, choose **Custom**, and paste that URL.

The workflow checks upstream GitHub releases hourly and publishes stable ZIP releases that include a GitHub SHA-256 digest. Decky uses the `versions` endpoint to check for updates. The store does not re-host third-party plugin ZIPs; downloads come directly from each original GitHub release.

## Add your own plugins later

Add another entry to `catalog.json` with its GitHub repository and display name. The repository must publish a Decky-compatible ZIP release with a SHA-256 digest. If its release contains multiple ZIPs, set `asset_include` to a distinctive filename fragment. Then commit the change; the workflow rebuilds the catalog.

## Important

- Only stable releases are listed; prereleases and drafts are excluded.
- Releases without a published SHA-256 digest are not offered.
- Plugins are maintained by their original authors. This store does not modify their code or guarantee future Windows compatibility.
- Switching Decky to a Custom store changes the store source; switch back to Default to return to the official catalog.
