# -*- coding: utf-8 -*-
"""
Arma el sitio publicable de MundoVinilo a partir de datos.json:

  sitio/index.html            la pagina principal (carga los discos desde datos.json, liviana)
  sitio/datos.json            los discos en formato compacto
  sitio/artista/<nombre>/     una pagina por artista, para que Google la encuentre
  sitio/sitemap.xml, robots.txt, estilos.css

Uso:  python sitio.py
La direccion del sitio se toma de la variable SITIO_URL (la pone GitHub Actions).
"""
import csv, datetime, json, os, re, time, unicodedata, html, shutil
from collections import defaultdict, Counter
from pathlib import Path

CARPETA = Path(__file__).parent
SALIDA = CARPETA / "sitio"
URL = os.environ.get("SITIO_URL", "").rstrip("/")
ACCESORIO = re.compile(r"\b(p[uú]as?|agujas?|c[aá]psulas?|stylus|slipmat|tocadiscos|giradiscos|cepillo|limpiador)\b", re.I)


# ---------- mismas reglas que la pagina, para que todo coincida ----------
def norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")

def clave(s):
    s = re.sub(r"^the\s+", "", norm(s)).replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()

def clave_titulo(t):
    t = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", norm(t))
    t = re.sub(r"\b(vinilo|vinyl|lp|2lp|nuevo|importado|nacional|edicion|remaster(ed|izado)?|180 ?g(r|rs)?)\b", " ", t)
    return clave(t)

def limpiar_artista(a):
    a = (a or "").strip()
    a = re.sub(r"^lp\]?\s+(?=\S)", "", a, flags=re.I)
    a = re.sub(r"\s*[:;,\-–]+$", "", a)
    a = re.sub(r"\s*\*+$", "", a)
    a = re.sub(r"\s*\(\d+\)$", "", a)
    m = re.match(r"^(.+),\s*(the|los|las|la|el)$", a, re.I)
    if m:
        a = m.group(2).capitalize() + " " + m.group(1)
    return a

def _acentos(s): return sum(1 for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) == "Mn")
def _sigla(s): return 1 if s == s.upper() and (len(re.sub(r"[^A-Za-z]", "", s)) <= 5 or re.search(r"[./]", s)) else 0
def _lindo(s): return 1 if (s != s.upper() or len(s) <= 4 or re.search(r"[./]", s)) else 0
def _mayusc(s):
    w = s.split()
    return sum(1 for x in w if re.match(r"[A-ZÁÉÍÓÚÑ0-9]", x)) / max(len(w), 1)

def unificar_artistas(discos):
    for d in discos:
        d["artista"] = limpiar_artista(d.get("artista"))
        if not d.get("titulo"):
            d["titulo"] = d.get("formato") or "Sin título"
    graf = defaultdict(Counter)
    for d in discos:
        if d["artista"]:
            graf[clave(d["artista"])][d["artista"]] += 1
    alias = {}
    for k in graf:
        p = k.split(" ")
        if len(p) == 2:
            r = p[1] + " " + p[0]
            if r in graf and r not in alias and sum(graf[r].values()) >= sum(graf[k].values()):
                alias[k] = r
    nombre = {}
    for k, op in graf.items():
        if k in alias:
            continue
        total = sum(op.values())
        con_the = sum(n for g, n in op.items() if re.match(r"the\s", g, re.I))
        usar_the = (con_the >= 2 and con_the >= total * 0.15) or con_the >= total * 0.5
        mejor = sorted(op.items(), key=lambda o: (
            -(1 if usar_the and re.match(r"the\s", o[0], re.I) else 0), -_acentos(o[0]), -_sigla(o[0]),
            -_lindo(o[0]), -_mayusc(o[0]), -o[1]))[0][0]
        nombre[k] = mejor
    for k, r in alias.items():
        nombre[k] = nombre.get(r, k)
    for d in discos:
        if d["artista"]:
            d["artista"] = nombre[clave(d["artista"])]
    return discos

def agrupar(discos):
    grupos = {}
    for d in discos:
        k = (clave(d["artista"]) + "|" + clave_titulo(d["titulo"])) if d["artista"] else "x|" + d["link"]
        g = grupos.setdefault(k, {"artista": d["artista"], "titulo": d["titulo"], "portada": "", "ofertas": []})
        g["ofertas"].append(d)
        if not g["portada"] and d.get("portada"):
            g["portada"] = d["portada"]
        if len(d["titulo"]) < len(g["titulo"]) and clave_titulo(d["titulo"]):
            g["titulo"] = d["titulo"]
    for g in grupos.values():
        g["ofertas"].sort(key=lambda o: o["precio"])
    return list(grupos.values())


# ---------- utilidades ----------
def slug(s):
    s = re.sub(r"[^a-z0-9]+", "-", norm(s).replace("&", " y ")).strip("-")
    return s[:60] or "artista"

def plata(n): return "$ " + f"{int(round(n)):,}".replace(",", ".")
e = lambda s: html.escape(str(s or ""), quote=True)

def estilos_de(plantilla):
    m = re.search(r"<style>(.*?)</style>", plantilla, re.S)
    return m.group(1).strip() if m else ""


# ---------- pagina de artista ----------
PAL = [("#C0201A", "#FFFDF7"), ("#111111", "#ECE6DA"), ("#F2C230", "#111111"), ("#2E5E9E", "#FFFDF7"),
       ("#FFFDF7", "#111111"), ("#6C8F4E", "#FFFDF7"), ("#E07A3F", "#111111"), ("#B9B2A4", "#111111")]
ROT = [-1.2, 0.8, -0.6, 1.4, 0.6, -1.4, 1, -0.8]

def pagina_artista(nombre, s, grupos, fecha, vecinos):
    tiendas = sorted({o["tienda"] for g in grupos for o in g["ofertas"]})
    minimo = min(o["precio"] for g in grupos for o in g["ofertas"])
    titulo = f"Vinilos de {nombre} en Buenos Aires: precios en {len(tiendas)} disquería{'s' if len(tiendas) > 1 else ''} | MundoVinilo"
    desc = (f"{len(grupos)} vinilo{'s' if len(grupos) > 1 else ''} de {nombre} a la venta en {', '.join(tiendas[:4])}"
            f"{' y más' if len(tiendas) > 4 else ''}. Desde {plata(minimo)}. Compará precios entre disquerías de CABA.")
    tarjetas = []
    for i, g in enumerate(sorted(grupos, key=lambda g: g["ofertas"][0]["precio"])):
        p = PAL[i % 8]
        img = f'<img loading="lazy" src="{e(g["portada"])}" alt="{e(nombre)} – {e(g["titulo"])}" onerror="this.remove()">' if g["portada"] else ""
        filas = "".join(
            f'<a class="ofila" href="{e(o["link"])}" target="_blank" rel="noopener nofollow"><span>{e(o["tienda"])}'
            f'<small>{"Usado" if o["usado"] else "Nuevo"}{(" · " + e(o["formato"])) if o.get("formato") else ""}</small></span>'
            f'<b>{plata(o["precio"])}</b></a>'
            for o in g["ofertas"])
        tarjetas.append(
            f'<article class="disco estatico" style="transform:rotate({ROT[i % 8]}deg)">'
            f'<div class="tapa" style="background:{p[0]}"><span class="cinta"></span><span class="nom" style="color:{p[1]}">{e(g["titulo"])}</span>{img}</div>'
            f'<h2 class="tit2">{e(g["titulo"])}</h2><div class="ofilas">{filas}</div></article>')
    otros = "".join(f'<a href="../{e(v[1])}/">{e(v[0])}</a>' for v in vecinos)
    canon = f'<link rel="canonical" href="{URL}/artista/{s}/">' if URL else ""
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(titulo)}</title><meta name="description" content="{e(desc)}">{canon}
<meta property="og:title" content="{e(titulo)}"><meta property="og:description" content="{e(desc)}">
{f'<meta property="og:image" content="{e(grupos[0]["portada"])}">' if grupos[0]["portada"] else ''}
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Anton&family=Courier+Prime:wght@400;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../../estilos.css"></head>
<body><div class="wrap">
<header><a href="../../" class="logo-chico">MundoVinilo</a></header>
<div><h1 class="h1-artista">Vinilos de {e(nombre)}</h1>
<p class="bajada">{len(grupos)} disco{'s' if len(grupos) > 1 else ''} en {len(tiendas)} disquería{'s' if len(tiendas) > 1 else ''} de Buenos Aires · desde {plata(minimo)} · actualizado el {e(fecha)}</p>
<a class="volver" href="../../?artista={e(s)}">Ver en el buscador →</a></div>
<div class="grilla">{''.join(tarjetas)}</div>
<nav class="otros"><p>Otros artistas</p>{otros}</nav>
<footer>Precios al {e(fecha)}. Pueden haber cambiado: confirmá en cada tienda. <a href="../../">MundoVinilo</a> junta lo que hay en las disquerías de Buenos Aires.</footer>
</div></body></html>"""


EXTRA_CSS = """
.logo-chico{font:34px 'Anton',sans-serif;text-transform:uppercase}
.h1-artista{margin:0;font:clamp(36px,7vw,64px)/.95 'Anton',sans-serif;text-transform:uppercase}
.bajada{margin:10px 0 14px;font-size:15px}
.volver{display:inline-block;background:#111;color:#ECE6DA;padding:10px 16px;font:16px 'Anton',sans-serif;text-transform:uppercase}
.disco.estatico{cursor:default}
.tit2{margin:0;font-size:15px;font-weight:700;line-height:1.3}
.ofilas{display:flex;flex-direction:column;gap:6px}
.ofila{display:flex;justify-content:space-between;gap:8px;align-items:center;border:2px solid #111;background:#FFFDF7;padding:6px 8px;font-size:13px}
.ofila small{display:block;color:#5E5A52;font-size:11px}
.ofila b{white-space:nowrap}
.ofila:hover{background:#F3E3A6}
.otros{display:flex;flex-wrap:wrap;gap:8px 14px;font-size:14px;border-top:3px solid #111;padding-top:14px}
.otros p{width:100%;margin:0;font:18px 'Anton',sans-serif;text-transform:uppercase}
.otros a{text-decoration:underline}
.letras{display:flex;flex-direction:column;gap:18px}
.letra{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:14px}
.letra h2{width:100%;margin:0;font:30px 'Anton',sans-serif;border-bottom:3px solid #111}
.letra a:hover{color:#C0201A}
.letra small{color:#5E5A52}
"""


def novedades_del_historial(dias=7):
    """Lee historial/eventos.csv: que discos entraron y cuales bajaron de precio en los ultimos dias."""
    arch = CARPETA / "historial" / "eventos.csv"
    if not arch.exists():
        return {}, {}
    with arch.open(encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    if not filas:
        return {}, {}
    primera = min(r["fecha"] for r in filas)              # el primer dia todo es "alta": no cuenta como novedad
    desde = (datetime.date.today() - datetime.timedelta(days=dias)).isoformat()
    ingresos, antes = {}, {}
    for r in filas:
        if r["fecha"] <= primera or r["fecha"] < desde:
            continue
        clave = r["link"] if "docs.google" not in r["link"] else f'insomnio|{r["artista"]}|{r["titulo"]}'
        if r["evento"] == "alta":
            ingresos[clave] = r["fecha"]
        elif r["evento"] == "precio" and r["precio"] and r["precio_anterior"]:
            if int(r["precio"]) < int(r["precio_anterior"]):
                antes[clave] = max(int(r["precio_anterior"]), antes.get(clave, 0))
            else:
                antes.pop(clave, None)                    # si despues volvio a subir, ya no es rebaja
    return ingresos, antes


def main():
    crudos = json.loads((CARPETA / "datos.json").read_text(encoding="utf-8"))
    fecha = time.strftime("%d/%m/%Y")
    discos = [d for d in crudos if d.get("precio", 0) >= 3000 and not ACCESORIO.search(d.get("artista", "") + " " + d.get("titulo", ""))]
    for d in discos:
        d["artista_original"] = d.get("artista", "")
    unificar_artistas(discos)

    if SALIDA.exists():
        shutil.rmtree(SALIDA)
    (SALIDA / "artista").mkdir(parents=True)

    # 1. datos compactos: lista de tiendas + filas cortas (sin repetir nombres de campos)
    tiendas = sorted({d["tienda"] for d in discos})
    ti = {t: i for i, t in enumerate(tiendas)}
    ingresos, antes = novedades_del_historial()
    def k_hist(d):
        return d["link"] if "docs.google" not in d["link"] else f'insomnio|{d.get("artista_original", d["artista"])}|{d["titulo"]}'
    filas = []
    for d in discos:
        k = k_hist(d)
        previo = antes.get(k, 0)
        filas.append([d["artista"], d["titulo"], d.get("formato", ""), int(d["precio"]), 1 if d.get("usado") else 0,
                      d.get("etiqueta", ""), ti[d["tienda"]], d["link"], d.get("portada", ""), d.get("alt", ""),
                      ingresos.get(k, ""), previo if previo > int(d["precio"]) else ""])
    print(f"Novedades: {sum(1 for f in filas if f[10])} recien llegados, {sum(1 for f in filas if f[11])} bajaron de precio.")
    for f in filas:                       # sacar campos vacios del final
        while f and f[-1] in ("", None):
            f.pop()
    (SALIDA / "datos.json").write_text(json.dumps({"fecha": fecha, "tiendas": tiendas, "d": filas},
                                                  ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # 2. pagina principal y estilos
    plantilla = (CARPETA / "plantilla.html").read_text(encoding="utf-8")
    (SALIDA / "estilos.css").write_text(estilos_de(plantilla) + EXTRA_CSS, encoding="utf-8")
    (SALIDA / "index.html").write_text(plantilla.replace("__FECHA__", fecha), encoding="utf-8")

    # 3. una pagina por artista
    por_artista = defaultdict(list)
    for g in agrupar(discos):
        if g["artista"]:
            por_artista[g["artista"]].append(g)
    nombres = sorted(por_artista, key=lambda n: clave(n))
    slugs, usados = {}, set()
    for n in nombres:
        s = slug(n)
        base, i = s, 2
        while s in usados:
            s = f"{base}-{i}"; i += 1
        usados.add(s); slugs[n] = s
    for idx, n in enumerate(nombres):
        vecinos = [(m, slugs[m]) for m in nombres[max(0, idx - 6): idx] + nombres[idx + 1: idx + 7]]
        d = SALIDA / "artista" / slugs[n]
        d.mkdir()
        (d / "index.html").write_text(pagina_artista(n, slugs[n], por_artista[n], fecha, vecinos), encoding="utf-8")
    # indice A-Z de todos los artistas (ayuda a que Google llegue a cada pagina)
    letras = defaultdict(list)
    for n in nombres:
        c = clave(n)[:1].upper()
        letras[c if c.isalpha() else "#"].append(n)
    bloques = "".join(f'<section class="letra"><h2>{e(l)}</h2>' + "".join(
        f'<a href="{e(slugs[n])}/">{e(n)} <small>{len(por_artista[n])}</small></a>' for n in letras[l]) + "</section>"
        for l in sorted(letras, key=lambda x: (x == "#", x)))
    (SALIDA / "artista" / "index.html").write_text(f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Todos los artistas con vinilos en disquerías de Buenos Aires | MundoVinilo</title>
<meta name="description" content="{len(nombres)} artistas con vinilos a la venta en disquerías de Buenos Aires. Elegí uno y compará precios entre tiendas.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Anton&family=Courier+Prime:wght@400;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../estilos.css"></head>
<body><div class="wrap"><header><a href="../" class="logo-chico">MundoVinilo</a></header>
<h1 class="h1-artista">Todos los artistas</h1><p class="bajada">{len(nombres)} artistas con vinilos en las disquerías de Buenos Aires · actualizado el {e(fecha)}</p>
<div class="letras">{bloques}</div>
<footer><a href="../">Volver al buscador</a></footer></div></body></html>""", encoding="utf-8")

    # indice para que la pagina principal traduzca ?artista=slug
    (SALIDA / "artistas.json").write_text(json.dumps({slugs[n]: n for n in nombres}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # 4. para Google
    if URL:
        hoy = time.strftime("%Y-%m-%d")
        urls = [f"{URL}/", f"{URL}/artista/"] + [f"{URL}/artista/{slugs[n]}/" for n in nombres]
        (SALIDA / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(f"<url><loc>{u}</loc><lastmod>{hoy}</lastmod></url>" for u in urls) + "\n</urlset>\n", encoding="utf-8")
        (SALIDA / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {URL}/sitemap.xml\n", encoding="utf-8")
    for extra in CARPETA.glob("google*.html"):          # archivo de verificacion de Search Console, si lo agregaste
        shutil.copy(extra, SALIDA / extra.name)
    (SALIDA / ".nojekyll").write_text("", encoding="utf-8")
    print(f"Sitio listo en {SALIDA}: {len(discos)} discos, {len(nombres)} paginas de artista.")


if __name__ == "__main__":
    main()
