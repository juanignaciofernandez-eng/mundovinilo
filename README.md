# MundoVinilo

Buscador de vinilos que junta lo que hay a la venta en disquerías de Buenos Aires y compara precios entre tiendas.

**Tiendas:** Maniac Records, Insomnio Discos, Muzik Saved My Life, Exit Music Records, Exiles Records, Vader Records, Animals Records, Yenny / El Ateneo, LEF Casa de Música y Guilles.

## Cómo funciona

1. `actualizar.py` lee el catálogo de cada tienda (Tiendanube, WooCommerce, planillas y sitemaps públicos), separa artista y título, limpia nombres y marca nuevos y usados.
2. Busca la portada original de cada disco en Deezer y MusicBrainz / Cover Art Archive.
3. `sitio.py` unifica cómo se escribe cada artista, junta el mismo disco de distintas tiendas y arma el sitio: buscador, una página por artista y el sitemap.
4. GitHub Actions corre todo esto cada madrugada y publica el resultado en GitHub Pages.

## Correrlo en tu compu

```
pip install requests beautifulsoup4 openpyxl
python actualizar.py --sin-portadas      # lee las tiendas y arma mundovinilo.html
python actualizar.py --tiendas maniac    # vuelve a leer solo una tienda
python sitio.py                          # arma la carpeta sitio/ para publicar
```

Los precios pueden cambiar: siempre confirmá en la tienda.
