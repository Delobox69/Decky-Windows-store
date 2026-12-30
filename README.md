# Decky-Windows-store

Tienda comunitaria independiente para Decky Loader en Windows 10/11.

## Validación de compatibilidad Windows

Los seis plugins aparecen en la lista de plugins confirmados por un instalador comunitario de Decky para Windows: [decky-windows-installer](https://github.com/sharkusmanch/decky-windows-installer). Es una referencia comunitaria, no una certificación oficial ni una prueba ejecutada en todos los equipos.

| Plugin | Repositorio | Paquete/versionado detectado | Estado |
|---|---|---|---|
| CSS Loader | [DeckThemes/SDH-CssLoader](https://github.com/DeckThemes/SDH-CssLoader) | `SDH-CSSLoader-Decky.zip`, v2.1.2 | Windows confirmado por referencia comunitaria; lanzamiento upstream antiguo |
| SteamGridDB | [SteamGridDB/decky-steamgriddb](https://github.com/SteamGridDB/decky-steamgriddb) | No hay releases públicos; se compila desde `main`, paquete `DeckySteamGridDB` | El código incluye una rama específica para Windows |
| ProtonDB Badges | [bschelst/protondb-decky](https://github.com/bschelst/protondb-decky) | `protondb-decky.zip`, v1.4.1 | Windows confirmado por referencia comunitaria |
| PlayTime | [0u73r-h34v3n/SDH-PlayTime](https://github.com/0u73r-h34v3n/SDH-PlayTime) | `SDH-PlayTime.zip`, v3.3.2 | Windows confirmado por referencia comunitaria |
| TabMaster | [Tormak9970/TabMaster](https://github.com/Tormak9970/TabMaster) | `TabMaster_v3.1.1.zip` | Windows confirmado por referencia comunitaria |
| PlayCount | [itsOwen/playcount-decky](https://github.com/itsOwen/playcount-decky) | `PlayCount.zip`, v1.7 | Windows confirmado por referencia comunitaria |

No he ejecutado estos plugins en tu PC. La compatibilidad puede variar según la versión de Steam, Decky Loader y Windows. Instálalos de uno en uno y conserva una forma de desinstalarlos si alguno falla.

## Cómo funciona el generador

- CSS Loader, ProtonDB Badges, PlayTime, TabMaster y PlayCount se descargan desde el ZIP exacto publicado por sus desarrolladores.
- El generador calcula SHA-256 cuando GitHub no publica el digest del archivo y comprueba los digests que sí publica.
- SteamGridDB no tiene releases públicos en el repositorio consultado. Se compila desde el repositorio upstream con pnpm y se empaqueta siguiendo el layout de su workflow de publicación. El ZIP resultante se aloja en GitHub Pages dentro de `artifacts/`.
- Se excluyen borradores y prereleases. Las versiones más recientes aparecen primero.
- Si falla la obtención o validación de cualquiera de los seis paquetes, el workflow se detiene y no publica un catálogo parcial.

## Publicación

1. En GitHub, abre **Settings → Pages** y selecciona **GitHub Actions** como fuente.
2. Ejecuta **Actions → Build and publish store → Run workflow** o espera la ejecución programada cada hora.
3. El catálogo público se publicará en:

   `https://delobox69.github.io/Decky-Windows-store/plugins.json`

4. Los ZIP generados para SteamGridDB estarán bajo:

   `https://delobox69.github.io/Decky-Windows-store/artifacts/`

5. Despliega `worker.js` como Cloudflare Worker y configura la URL real del Worker en Decky.
6. Para activar el contador real de descargas, crea un namespace de **Workers KV** en Cloudflare y añádelo al Worker en **Settings → Bindings → Add → KV namespace**:
   - Variable name: `DOWNLOAD_COUNTS`
   - KV namespace: el namespace que acabas de crear.
7. Guarda los cambios y vuelve a desplegar el Worker. Cuando el binding está activo, la tienda muestra el total de descargas registradas por el Worker y los ZIP se sirven mediante redirecciones que incrementan ese contador.

El contador empieza en cero al activarlo; no importa automáticamente las descargas históricas de GitHub. Se cuenta cada solicitud GET que llega al enlace de descarga del Worker, no se verifica que el cliente haya terminado de guardar el ZIP.

## Añadir plugins propios

Añade una entrada a `catalog.json` con un ID único, nombre, repositorio y selector de paquete. Usa `asset_name` para un ZIP exacto o `asset_regex` si el nombre cambia según la versión. Si un desarrollador no publica ZIP de release, puede añadirse un proceso `build_from_source` específico y revisado para ese proyecto.

La tienda no modifica el código de los desarrolladores y no está afiliada a Valve ni al equipo oficial de Decky Loader.
