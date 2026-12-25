# MundoVinilo

**Buscador de vinilos que junta lo que hay a la venta en las disquerías de Buenos Aires y compara precios entre tiendas.** Se actualiza solo todos los días.

🔗 **[juanignaciofernandez-eng.github.io/mundovinilo](https://juanignaciofernandez-eng.github.io/mundovinilo/)**

| | |
|---|---|
| Tiendas | 10 (Maniac, Insomnio, Muzik Saved My Life, Exit, Exiles, Vader, Animals, Yenny / El Ateneo, LEF, Guilles) |
| Discos | ~19.000 publicaciones → ~15.000 discos distintos |
| Artistas | ~5.600, cada uno con su página |
| Actualización | diaria y automática (GitHub Actions) |

## El problema

Cada disquería tiene su propia web, con nombres escritos a su manera, sin un buscador común. Para saber dónde está más barato un disco hay que entrar a diez sitios.

## Cómo funciona (pipeline de datos)

```
10 tiendas  →  extracción  →  limpieza y normalización  →  cruce entre tiendas  →  sitio + historial
```

1. **Extracción** (`actualizar.py`): cada tienda usa una tecnología distinta, así que hay un lector por tipo de fuente.
   - APIs de WooCommerce (Vader, Muzik Saved My Life).
   - Catálogos de Tiendanube (Maniac, Exit, Animals, Yenny, LEF).
   - Una planilla de Google Sheets (Insomnio).
   - El sitemap público y las páginas de producto (Guilles).
2. **Limpieza**: los nombres vienen muy sucios (`"Vinilo Simple In The City Charly GarcÌa & Sting Vinilo Simple"`).
   - Separa artista y álbum, aunque venga sin separador, usando los artistas que ya conocen las otras tiendas.
   - Corrige acentos rotos, da vuelta los "Apellido Nombre" y saca del título el formato (Nuevo, Importado, 180g, Purple Vinyl…).
   - Marca nuevos y usados, con el estado del disco (M, NM, EX, VG+).
   - Saca accesorios y precios absurdos.
3. **Normalización de artistas** (`sitio.py`): unifica las distintas escrituras de un mismo artista ("Weeknd" / "The Weeknd", "Ac/dc" / "AC/DC", "Rolling Stones, The") con reglas de prioridad: acentos, siglas, uso de "The" según cuántas tiendas lo escriben así.
4. **Cruce entre tiendas**: agrupa el mismo disco publicado en distintas tiendas, para mostrar dónde sale menos.
5. **Portadas**: completa las tapas faltantes o de baja calidad con Deezer y MusicBrainz / Cover Art Archive, con memoria para no repetir búsquedas.
6. **Historial de precios** (`historial.py`): cada día guarda solo lo que cambió (altas, bajas, cambios de precio) en `historial/eventos.csv`, para analizar después cómo se mueve el mercado.
7. **Publicación**: genera el buscador, una página por artista y el sitemap, y lo publica en GitHub Pages.

Si una tienda falla un día, se conservan sus datos del día anterior y el sitio no se rompe.

## El sitio

- Búsqueda con sugerencias de artista, sin importar acentos ni mayúsculas.
- Filtros por nuevo o usado, y orden por precio.
- Ficha de cada disco con todas las tiendas donde está, ordenadas por precio.
- Favoritos guardados en el navegador, sin cuenta, con aviso cuando baja el precio o el disco aparece en otra tienda.
- Una página por artista, pensada para que aparezca en Google.

## Tecnologías

Python (requests, BeautifulSoup, openpyxl) · HTML, CSS y JavaScript sin frameworks · GitHub Actions · GitHub Pages

## Correrlo en tu compu

```
pip install requests beautifulsoup4 openpyxl
python actualizar.py --sin-portadas      # lee las tiendas y arma mundovinilo.html
python actualizar.py --tiendas maniac    # vuelve a leer solo una tienda
python historial.py                      # anota los cambios de precio
python sitio.py                          # arma la carpeta sitio/ para publicar
```

Los precios pueden cambiar: siempre confirmá en la tienda.
