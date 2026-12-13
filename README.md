# Decky-Windows-store

Tienda comunitaria independiente para Decky Loader, centrada en plugins que puedan funcionar en Windows 10/11.

**Estado: estructura inicial en preparación.** Todavía no publiques esta dirección en Decky: primero hay que validar los seis plugins en Windows y desplegar el endpoint con CORS. GitHub Pages por sí solo no resuelve el preflight CORS que genera Decky al enviar `X-Decky-Version`.

## Plugins previstos

- CSS Loader — [DeckThemes/SDH-CssLoader](https://github.com/DeckThemes/SDH-CssLoader)
- SteamGridDB — [SteamGridDB/decky-steamgriddb](https://github.com/SteamGridDB/decky-steamgriddb)
- ProtonDB Badges — [bschelst/protondb-decky](https://github.com/bschelst/protondb-decky)
- PlayTime — [0u73r-h34v3n/SDH-PlayTime](https://github.com/0u73r-h34v3n/SDH-PlayTime)
- TabMaster — [Tormak9970/TabMaster](https://github.com/Tormak9970/TabMaster)
- PlayCount — [itsOwen/playcount-decky](https://github.com/itsOwen/playcount-decky)

La inclusión en esta lista no constituye una certificación de compatibilidad con Windows. Cada plugin debe superar la comprobación de su paquete, dependencias y funcionamiento en Windows antes de aparecer como instalable.

## Cómo se publicará

1. GitHub Actions ejecutará `build_store.py` cada hora y generará `site/plugins.json` con los ZIP publicados por los desarrolladores.
2. GitHub Pages alojará ese JSON.
3. `worker.js` se desplegará como Cloudflare Worker para responder a las solicitudes CORS de Decky y exponer el endpoint de actualizaciones `/versions`.
4. Cuando el Worker esté desplegado y probado, se añadirá aquí la URL definitiva para configurar en Decky.

No se ha creado ni desplegado todavía ningún Worker de Cloudflare; por tanto, no existe aún una URL de tienda operativa.

## Añadir plugins propios

Añade una entrada a `catalog.json` con el identificador, nombre visible y repositorio GitHub. El generador necesita una publicación estable con un ZIP instalable que incluya `plugin.json`. Si el repositorio publica varios ZIP, habrá que definir un filtro de nombre de activo para seleccionar el correcto.

## Seguridad y mantenimiento

- Solo se deben ofrecer versiones estables, no borradores ni prereleases.
- Cada ZIP publicado en el catálogo debe tener un SHA-256 calculado o publicado por GitHub.
- Los ZIP se descargan desde el repositorio original del desarrollador; esta tienda no modifica el código.
- Los plugins pueden requerir dependencias o APIs exclusivas de SteamOS/Linux. No se anunciará compatibilidad Windows sin pruebas.
- Esta tienda no está afiliada a Valve ni al equipo de Decky Loader.
