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
from difflib import SequenceMatcher
import csv, datetime, json, os, re, time, unicodedata, html, shutil
from collections import defaultdict, Counter
from pathlib import Path

CARPETA = Path(__file__).parent
SALIDA = CARPETA / "sitio"
URL = os.environ.get("SITIO_URL", "").rstrip("/")
TIENDAS_ORDEN, CONTACTO = [], ""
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

def juntar_alias(discos):
    """Junta artistas que son el mismo con otro nombre:
    - lista a mano (alias_artistas.json): cambios de nombre como Ye -> Kanye West
    - 'Spinetta' -> 'Luis Alberto Spinetta': solo el apellido, si los dos comparten al menos un disco
    - 'Tom Petty And The Heartbreakers' -> 'Tom Petty': el artista con su banda, si el artista solo tiene mas discos
    - 'Snoop Dogg Featuring X' -> 'Snoop Dogg', 'RSD2025 Snoop Dogg' -> 'Snoop Dogg'
    Devuelve la lista de cambios, para revisarlos."""
    try:
        manual = {clave(k): v for k, v in json.loads((CARPETA / "alias_artistas.json").read_text(encoding="utf-8")).items() if not k.startswith("_")}
    except (OSError, ValueError):
        manual = {}
    cuenta = Counter(d["artista"] for d in discos if d["artista"])
    titulos = defaultdict(set)
    for d in discos:
        if d["artista"]:
            titulos[d["artista"]].add(clave_titulo(d["titulo"]))
    por_clave = {}
    for a, n in cuenta.items():
        k = clave(a)
        if k not in por_clave or n > cuenta[por_clave[k]]:
            por_clave[k] = a
    existe = lambda nombre: por_clave.get(clave(nombre))
    destinos_manual = {clave(v): v for v in manual.values()}
    destino = {}
    for a, n in cuenta.items():
        k = clave(a)
        if k in manual:
            destino[a] = manual[k]; continue
        if k in destinos_manual and a != destinos_manual[k]:     # 'Guns N Roses' -> la escritura elegida a mano
            destino[a] = destinos_manual[k]; continue
        b = re.sub(r"^(rsd|record store day)\s*\d{2,4}\s+", "", a, flags=re.I)
        b = re.split(r"\s+(?:feat\.?|featuring|ft\.)\s+", b, flags=re.I)[0].strip()
        m = re.match(r"^(.+?)\s+(?:and|&|y)\s+(?:the|his|her|sus|su)\s+.+$", b, re.I)
        if m:
            base = m.group(1).strip()
            w = base.split()
            for cand in (base, " ".join(w[1:] + w[:1]) if len(w) == 2 else None):   # 'Marley Bob' -> 'Bob Marley'
                c = existe(cand) if cand else None
                if c and c != a and cuenta[c] >= 2 and cuenta[c] >= cuenta[a]:
                    destino[a] = c; break
            if a in destino: continue
        if b != a and existe(b) and existe(b) != a:
            destino[a] = existe(b); continue
        if len(a.split()) == 1 and len(clave(a)) >= 4:
            cands = [x for x in cuenta if x != a and len(x.split()) >= 2 and clave(x).split()[-1] == clave(a)
                     and titulos[a] & titulos[x]                   # comparten al menos un disco
                     and cuenta[x] > cuenta[a]                     # el nombre completo es el mas usado
                     and len(set(clave(x).split())) == len(clave(x).split())   # no 'danzig danzig'
                     and not re.search(r"[&/+]|\b(and|y)\b", x, re.I)]
            if len(cands) == 1:
                destino[a] = cands[0]
    # resolver cadenas: 'Snoop Doggy Dogg Featuring X' -> 'Snoop Doggy Dogg' -> 'Snoop Dogg'
    for a in list(destino):
        vistos, b = {a}, destino[a]
        while b in destino and b not in vistos:
            vistos.add(b); b = destino[b]
        destino[a] = b
    for d in discos:
        if d["artista"] in destino:
            d["artista"] = destino[d["artista"]]
        if d["artista"] and d["artista"] == d["artista"].lower() and " " in d["artista"]:
            d["artista"] = d["artista"].title()                   # 'duran duran' -> 'Duran Duran'
    return sorted((a, b, cuenta[a]) for a, b in destino.items() if a != b)


UNION_SUELTA = {"the", "y", "and", "&", "de", "del", "la", "el", "los", "las", "con", "feat", "ft", "with", "vs"}

def juntar_nombres_cortados(discos):
    """'Selena' + 'Gomez Rare' -> 'Selena Gomez' + 'Rare': cuando el artista mas las primeras palabras del titulo
    forman un artista que ya existe en otras tiendas, los junto."""
    k_art = lambda a: re.sub(r"[^a-z0-9]+", " ", norm(a).replace("&", " ")).strip()
    cuenta, tiendas, forma = Counter(), defaultdict(set), {}
    for d in discos:
        k = k_art(d["artista"])
        if not k: continue
        cuenta[k] += 1
        tiendas[k].add(d["tienda"])
        forma.setdefault(k, Counter())[d["artista"]] += 1
    # artistas que en realidad son 'artista + pedazo del titulo' (ej. 'Doechii Alligator Bites Never' | 'Heal'):
    # existe otro disco cuyo 'artista + titulo' empieza igual. Esos se arreglan al reves.
    por_artista = defaultdict(list)
    for d in discos:
        por_artista[k_art(d["artista"])].append(k_art(d["titulo"]))
    completos = defaultdict(set)
    for a, ts in por_artista.items():
        for t in ts:
            completos[a].add(t)
    falsos = {}
    for k in list(cuenta):
        w = k.split()
        for n in range(1, len(w)):
            corto = " ".join(w[:n])
            if corto not in por_artista or cuenta[corto] < cuenta[k] or corto in UNION_SUELTA: continue
            if cuenta[corto] < 3 or len(tiendas[corto]) < 2: continue          # el corto tiene que ser un artista de verdad
            if len(corto) <= 3 or w[n] in {"y", "and", "e", "con", "with"}: continue   # 'Les ...', 'Pappo Y Hoy No Es Hoy'
            pedazo = " ".join(w[n:])
            # solo es 'artista falso' si se comio un pedazo claro del titulo: varias palabras, un numero,
            # un 'The' suelto, o repite el nombre ('Danzig Danzig'); o si sus titulos quedaron de una palabra
            titulos_cortos = all(len(t.split()) <= 1 for t in por_artista[k])
            claro = (len(pedazo.split()) >= 3 or pedazo.isdigit() or pedazo in UNION_SUELTA
                     or set(pedazo.split()) <= set(corto.split()) or (titulos_cortos and len(pedazo.split()) >= 2))
            if not claro: continue
            if any((pedazo + " " + t).strip() in completos[corto] or any(c.startswith(pedazo + " " + t) for c in completos[corto])
                   for t in por_artista[k] if t):
                falsos[k] = corto
                break
    def confiable(k, extra):
        if k in falsos: return False
        if cuenta[k] >= 3 or (cuenta[k] >= 2 and len(tiendas[k]) >= 2): return True
        # nombre + apellido ('Selena' + 'Gomez'): alcanza con que exista una vez
        return cuenta[k] >= 1 and len(extra.split()) == 1 and len(k.split()) == 2
    cambios = Counter()
    for d in discos:
        a = k_art(d["artista"])
        if a in falsos:
            corto = falsos[a]
            nuevo = forma[corto].most_common(1)[0][0]
            n = len(corto.split())
            palabras_art = d["artista"].split()
            # devolverle al titulo las palabras que se habia comido el artista
            sobrante = []
            vistos = 0
            for w in palabras_art:
                if vistos >= n: sobrante.append(w)
                elif k_art(w): vistos += 1
            cambios[(d["artista"], nuevo)] += 1
            d["artista"], d["titulo"] = nuevo, (" ".join(sobrante) + " " + d["titulo"]).strip()
    for d in discos:
        a = k_art(d["artista"])
        palabras = d["titulo"].split()
        # cada palabra del titulo con su forma normalizada (las que no tienen letras no cuentan)
        normal = [k_art(w) for w in palabras]
        mejor = None
        for k in (4, 3, 2, 1):
            idx = [i for i, w in enumerate(normal) if w][:k]
            if len(idx) < k or idx[-1] >= len(palabras) - 1:
                continue
            extra = " ".join(normal[i] for i in idx)
            cand = (a + " " + extra).strip() if a else extra
            if cand == a or not confiable(cand, extra): continue
            if normal[idx[-1]] in UNION_SUELTA: continue           # 'Beatles The'
            if set(extra.split()) <= set(a.split()): continue         # 'Danzig Danzig'
            if cuenta.get(a, 0) > cuenta[cand] * 3 and len(tiendas.get(a, ())) > len(tiendas[cand]):
                continue                                              # 'Charly Garcia' es mas grande que el duo
            mejor = (cand, idx[-1])
            break
        if not mejor: continue
        cand, ult = mejor
        resto = " ".join(palabras[ult + 1:]).lstrip(" -–—,:/").strip()
        if not resto or k_art(resto.split()[0]) in {"y", "and", "e", ""}: continue    # 'Intimo' + 'y Extremo': era el titulo
        nuevo = forma[cand].most_common(1)[0][0]
        cambios[(d["artista"], nuevo)] += 1
        d["artista"], d["titulo"] = nuevo, resto
    return cambios

EDICION = re.compile(r"(?i)\b(aniv|anniv|deluxe|edici|edition|live|en vivo|vol|part|parte|remix|mix|box|set|"
                     r"rpm|color|picture|reissue|remaster|bonus|tour|sessions?|singles?|greatest|best|\d+(th|°|º)?)\b|[:/()=|\[\]\-–]")

def completar_titulos_cortados(discos):
    """'When We All' (Animals) -> 'When We All Fall Asleep, Where Do We Go?': si una sola tienda tiene el titulo
    cortado y el largo aparece en otras tiendas, uso el largo para que queden juntos. No toca ediciones distintas."""
    por_art = defaultdict(lambda: defaultdict(lambda: {"tiendas": set(), "formas": Counter()}))
    for d in discos:
        x = por_art[clave(d["artista"])][clave_titulo(d["titulo"])]
        x["tiendas"].add(d["tienda"]); x["formas"][d["titulo"]] += 1
    arreglados = 0
    for d in discos:
        titulos = por_art[clave(d["artista"])]
        corto = clave_titulo(d["titulo"])
        palabras = corto.split()
        # corto pero con nombre propio: 2+ palabras, o una sola palabra larga ('Miseducation')
        if (len(palabras) < 3 and len(corto.replace(" ", "")) < 10) or len(titulos[corto]["tiendas"]) > 1:
            continue
        if corto == clave_titulo(d["artista"]):            # disco con el nombre de la banda ('Canned Heat')
            continue
        def empieza_igual(k):
            if k.startswith(corto + " "):
                return True
            # con un error de tipeo ('Misseducation' / 'Miseducation'), solo en nombres largos
            pref = " ".join(k.split()[:len(palabras)])
            return (len(corto) >= 10 and len(k.split()) > len(palabras)
                    and SequenceMatcher(None, corto, pref).ratio() >= 0.9)
        largos = [k for k in titulos if k != corto and empieza_igual(k)]
        if len(largos) != 1:
            continue
        largo = largos[0]
        forma = titulos[largo]["formas"].most_common(1)[0][0]
        sobra = forma[len(d["titulo"]):] if forma.lower().startswith(d["titulo"].lower()) else " ".join(forma.split()[len(d["titulo"].split()):])
        if len(titulos[largo]["tiendas"]) < 2 or len(largo.split()) < len(corto.split()) + 2 or EDICION.search(sobra):
            continue
        d["titulo"] = forma
        arreglados += 1
    return arreglados

CONECTOR = re.compile(r"(?i)^\s*(&|\+|y|and|x|feat\.?|ft\.?|featuring)\s+")

def sacar_colaborador_del_titulo(discos):
    """'Olivia Rodrigo' | '& Chappel Roan Expectations' -> 'Expectations' si ese disco del mismo artista ya existe."""
    titulos = defaultdict(dict)
    for d in discos:
        if not CONECTOR.match(d["titulo"]):
            titulos[clave(d["artista"])].setdefault(clave_titulo(d["titulo"]), d["titulo"])
    arreglados = 0
    for d in discos:
        if not CONECTOR.match(d["titulo"]):
            continue
        k = clave_titulo(d["titulo"])
        m = CONECTOR.match(d["titulo"])
        resto = clave_titulo(d["titulo"][m.end():])
        # tiene que sobrar un nombre entre el '&' y el titulo ('& Chappel Roan' + 'Expectations')
        mejores = [(len(c), t) for c, t in titulos[clave(d["artista"])].items()
                   if c and resto.endswith(" " + c) and len(resto) - len(c) > 3]
        if mejores:
            d["titulo"] = max(mejores)[1]
            arreglados += 1
    return arreglados

def agrupar(discos):
    grupos = {}
    for d in discos:
        # sin espacios: 'F-1 Trillion' = 'F1 Trillion', 'AC/DC' = 'ACDC', 'Vol.2' = 'Vol 2'
        k = (clave(d["artista"]).replace(" ", "") + "|" + clave_titulo(d["titulo"]).replace(" ", "")) if d["artista"] else "x|" + d["link"]
        g = grupos.setdefault(k, {"artista": d["artista"], "titulo": d["titulo"], "portada": "", "ofertas": []})
        g["ofertas"].append(d)
        if not g["portada"] and d.get("portada"):
            g["portada"] = d["portada"]
        if len(d["titulo"]) < len(g["titulo"]) and clave_titulo(d["titulo"]):
            g["titulo"] = d["titulo"]
    lista = juntar_ediciones(list(grupos.values()))
    for g in lista:
        g["ofertas"].sort(key=lambda o: o["precio"])
    return lista

EDIC_PY = re.compile(r"\b(deluxe|expanded|super|edition|edicion|ed|anniversary|aniversario|remaster(ed|izado)?|reissue|reedicion|"
                     r"limited|limitada|color(ed)?|colou?r|vinyl|vinilo|lp|2lp|3lp|doble|double|gatefold|180|180g|180gr|picture|disc|"
                     r"importado|nacional|nuevo|version|mono|stereo|bonus|tracks?|edt|\d{1,3}(th|st|nd|rd|°|º)|\d{4})\b")
SIGUE_PY = re.compile(r"^(vol|volume|volumen|part|parte|pt|ii|iii|iv|\d)")

COLORES_PY = re.compile(r"^(clear|crystal|transparent|translucent|marbled?|marble|splatter|swirl|smoke|smoky|opaque|neon|glow|black|white|red|blue|green|yellow|orange|pink|purple|violet|gold|golden|silver|grey|gray|brown|cream|amber|milky|rosa|azul|rojo|negro|blanco|verde|amarillo|naranja|violeta|dorado|plateado|transparente|cristal|indie|exclusive|exclusivo|variant|signed|firmado)$")

def base_disco(t):
    """Igual que baseDisco() de la pagina: 'Starboy: 10° Anniversary' -> 'starboy'."""
    b = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", norm(t))
    b = re.split(r"\s[-–—:/|]\s|\s*[:|]\s", b)[0]
    w = b.split()
    pri = 2 if len(w) > 1 and w[0] in ("the", "a", "an", "el", "la", "los", "las", "lo") else 1
    b = " ".join(w[:pri] + [" " if COLORES_PY.match(x) else x for x in w[pri:]])
    sin = EDIC_PY.sub(" ", b)
    k = clave(sin) or clave(b) or clave(re.sub(r"[()\[\]]", " ", norm(t))) or norm(t)      # '(subtract)' = 'Subtract'
    k = re.sub(r"^(the|a|an|el|la|los|las|lo) (?=\S)", "", k)                              # 'The Birds...' = 'Birds...'
    return k.replace(" ", "")

def casi_igual(a, b):
    """'no6collaborationsproject' / 'n6collaborationsproject': 1-2 letras de diferencia y los mismos numeros."""
    if min(len(a), len(b)) < 8 or re.findall(r"\d+", a) != re.findall(r"\d+", b) or abs(len(a) - len(b)) > 2:
        return False
    if a[0] != b[0] and "a" + a[:2] != b[:3] and "a" + b[:2] != a[:3]:          # 'Workin' no es 'Cookin'
        return False
    p = 0
    while p < len(a) and p < len(b) and a[p] == b[p]:
        p += 1
    if re.fullmatch(r"[ivxl]*", a[p:]) and re.fullmatch(r"[ivxl]*", b[p:]):     # 'II' / 'IV' al final
        return False
    tope = 2 if len(a) >= 12 else 1
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i]
        for j in range(1, len(b) + 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] != b[j - 1])))
        if min(cur) > tope:
            return False
        prev = cur
    return prev[-1] <= tope

def clave_exacta(t):
    k = clave_titulo(t) or clave(re.sub(r"[()\[\]]", " ", norm(t)))
    return re.sub(r"^(the|a|an|el|la|los|las|lo) (?=\S)", "", k).replace(" ", "")

def juntar_ediciones(lista):
    """Un album = una tarjeta (mismo criterio que la pagina principal)."""
    por_art = defaultdict(list)
    for g in lista:
        if g["artista"]:
            g["_b"] = base_disco(g["titulo"])
            por_art[clave(g["artista"])].append(g)
    fuera = set()
    for gs in por_art.values():
        bs = sorted({g["_b"] for g in gs}, key=len)
        canon = {}
        for b in bs:
            m = next((c for c in bs if len(c) >= 8 and len(c) < len(b) and b.startswith(c) and not SIGUE_PY.match(b[len(c):])), None) \
                or next((c for c in bs if c != b and c in canon and casi_igual(c, b)), None)
            canon[b] = canon.get(m, m) if m else b
        # las tarjetas solo se juntan si es el MISMO disco escrito distinto ('N*.6' / 'No.6');
        # las ediciones especiales ('Starboy: 10° Anniversary') quedan aparte
        unicos = []
        for g in gs:
            g["_b"] = canon[g["_b"]]
            k = clave_exacta(g["titulo"])
            m = next((x for x in unicos if x["_b"] == g["_b"] and (x["_x"] == k or casi_igual(x["_x"], k))), None)
            if m is None:
                g["_x"] = k; unicos.append(g); continue
            m["ofertas"].extend(g["ofertas"])
            if not m["portada"] and g["portada"]:
                m["portada"] = g["portada"]
            fuera.add(id(g))
        for m in unicos:
            n = Counter(o["titulo"] for o in m["ofertas"])
            if len(n) > 1:
                m["titulo"] = sorted(n.items(), key=lambda x: (-x[1], len(x[0])))[0][0]
    return [g for g in lista if id(g) not in fuera]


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
    url_pag = f"{URL}/artista/{s}/" if URL else ""
    return f"""<!doctype html>
<html lang="es"><head>{cabeza(titulo, desc, "../../", url_pag, grupos[0]["portada"])}</head>
<body><div class="wrap">
<header class="top"><a href="../../" class="logo-chico">MundoVinilo</a>{menu("../../")}</header>
<div><h1 class="h1-artista">Vinilos de {e(nombre)}</h1>
<p class="bajada">{len(grupos)} disco{'s' if len(grupos) > 1 else ''} en {len(tiendas)} disquería{'s' if len(tiendas) > 1 else ''} de Buenos Aires · desde {plata(minimo)} · actualizado el {e(fecha)}</p>
<a class="volver" href="../../?artista={e(s)}">Ver en el buscador →</a></div>
<div class="grilla">{''.join(tarjetas)}</div>
<nav class="otros"><p>Otros artistas</p>{otros}</nav>
{pie("../../", TIENDAS_ORDEN, fecha, CONTACTO)}
</div></body></html>"""


SITIOS_TIENDA = {
    "Maniac Records": "https://www.maniacrecords.com.ar",
    "Insomnio Discos": "https://docs.google.com/spreadsheets/d/1FS_xBceVVUJxUxmBKtEIr_kcojcQP2L6/htmlview",
    "Muzik Saved My Life": "https://muziksavedmylife.com",
    "Exit Music Records": "https://www.exitmusicrecords.com.ar",
    "Exiles Records": "https://www.exilesrecords.com",
    "Vader Records": "https://www.vaderrecords.com.ar",
    "Animals Records": "https://www.animalsrecords.com.ar",
    "Yenny / El Ateneo": "https://www.yenny-elateneo.com",
    "LEF Casa de Música": "https://lefcasademusica.com",
    "Guilles": "https://www.guilles.com.ar",
    "Jarana Records": "https://catalogo.jaranarecords.com.ar",
    "Abraxas Discos": "https://abraxasdiscos.com.ar",
    "La Cueva Musical": "https://lacuevamusical.com.ar",
    "Discos de Oro": "https://discosdeoro.com",
    "Plaza Música": "https://www.plazamusica.ar",
    "Mezcalito Records": "https://mezcalitorecords.com.ar",
}

def leer_config():
    try:
        return json.loads((CARPETA / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}

def menu(base):
    return (f'<nav class="menu"><a href="{base}">Buscar</a><a href="{base}artista/">Artistas</a>'
            f'<a href="{base}tiendas/">Tiendas</a></nav>')

def pie(base, tiendas, fecha, contacto):
    lista = "".join(f'<a href="{e(SITIOS_TIENDA.get(t, "#"))}" target="_blank" rel="noopener">{e(t)}</a>' for t in tiendas)
    mail = (f'<p>¿Tenés una disquería y querés aparecer, o encontraste un error? Escribime a '
            f'<a href="mailto:{e(contacto)}">{e(contacto)}</a>.</p>') if contacto else \
           '<p>¿Tenés una disquería y querés aparecer, o encontraste un error? Muy pronto va a haber un mail de contacto acá.</p>'
    return f"""<footer class="pie-sitio">
<div class="pie-cols">
  <div class="pie-marca"><b>MundoVinilo</b><p>Lo que hay en las disquerías de Buenos Aires, todo junto. Un proyecto de un coleccionista que se cansó de abrir diez pestañas para encontrar un disco.</p></div>
  <div><h5>Explorar</h5><a href="{base}">Buscador</a><a href="{base}artista/">Todos los artistas</a><a href="{base}tiendas/">Las tiendas</a></div>
  <div><h5>Tiendas</h5>{lista}</div>
  <div><h5>Contacto</h5>{mail}</div>
</div>
<div class="pie-legal">Precios actualizados el <span class="pie-fecha">{e(fecha)}</span>, tal como los publica cada tienda. Pueden cambiar: confirmá siempre antes de comprar. MundoVinilo no vende discos ni cobra comisión; cuando vas a una tienda, comprás directo con ella. © {time.strftime("%Y")} MundoVinilo · Hecho en Buenos Aires.</div>
</footer>"""

def cabeza(titulo, desc, base, url_pagina="", imagen=""):
    img = imagen or (f"{URL}/og.png" if URL else f"{base}og.png")
    canon = f'<link rel="canonical" href="{e(url_pagina)}">' if url_pagina else ""
    return f"""<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(titulo)}</title><meta name="description" content="{e(desc)}">{canon}
<meta property="og:type" content="website"><meta property="og:site_name" content="MundoVinilo">
<meta property="og:title" content="{e(titulo)}"><meta property="og:description" content="{e(desc)}"><meta property="og:image" content="{e(img)}">
<meta name="twitter:card" content="summary_large_image"><meta name="theme-color" content="#ECE6DA">
<link rel="icon" href="{base}favicon.svg" type="image/svg+xml"><link rel="icon" href="{base}favicon-32.png" sizes="32x32">
<link rel="apple-touch-icon" href="{base}apple-touch-icon.png"><link rel="manifest" href="{base}site.webmanifest">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Anton&family=Courier+Prime:wght@400;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{base}estilos.css">"""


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
.top{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
.menu{display:flex;gap:6px 18px;flex-wrap:wrap;font:15px 'Anton',sans-serif;text-transform:uppercase;letter-spacing:.03em}
.menu a{border-bottom:3px solid transparent;padding-bottom:2px}
.menu a:hover{border-color:#C0201A}
.pie-sitio{border-top:3px solid #111;padding-top:26px;margin-top:20px;font-size:13px;line-height:1.55}
.pie-cols{display:grid;grid-template-columns:1.4fr 1fr 1.2fr 1.3fr;gap:24px}
.pie-sitio .pie-cols a{display:block;margin:3px 0;text-decoration:none}
.pie-cols a:hover{color:#C0201A}
.pie-cols p{margin:6px 0 0}
.pie-sitio .pie-cols p a{display:inline;text-decoration:underline}
.pie-marca b{font:26px 'Anton',sans-serif;text-transform:uppercase}
.pie-sitio h5{margin:0 0 6px;font:16px 'Anton',sans-serif;text-transform:uppercase;letter-spacing:.04em}
.pie-legal{margin-top:24px;padding-top:14px;border-top:1px solid #C9C1B1;color:#5E5A52;font-size:12px}
.texto{max-width:680px;font-size:16px;line-height:1.65}
.texto h2{font:26px 'Anton',sans-serif;text-transform:uppercase;margin:30px 0 6px}
.texto a{text-decoration:underline}
.tiendas-lista{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:18px}
.tienda-card{border:3px solid #111;background:#FFFDF7;padding:16px 18px;display:flex;flex-direction:column;gap:6px}
.tienda-card h2{margin:0;font:26px 'Anton',sans-serif;text-transform:uppercase}
.tienda-card .num{font-size:14px;color:#3a3733}
.tienda-card .num b{font:22px 'Anton',sans-serif;color:#111}
.tienda-card a.ir{align-self:flex-start;margin-top:6px;background:#111;color:#ECE6DA;padding:8px 12px;font:15px 'Anton',sans-serif;text-transform:uppercase}
.tienda-card a.ir:hover{background:#C0201A}
@media (max-width:760px){.pie-cols{grid-template-columns:1fr 1fr}.pie-marca,.pie-cols>div:last-child{grid-column:1/-1}}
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
    global TIENDAS_ORDEN, CONTACTO
    CONTACTO = (leer_config().get("contacto") or "").strip()
    crudos = json.loads((CARPETA / "datos.json").read_text(encoding="utf-8"))
    fecha = time.strftime("%d/%m/%Y")
    discos = [d for d in crudos if d.get("precio", 0) >= 3000 and not ACCESORIO.search(d.get("artista", "") + " " + d.get("titulo", ""))]
    for d in discos:
        d["artista_original"] = d.get("artista", "")
    unificar_artistas(discos)
    cortados = juntar_nombres_cortados(discos)
    print(f"Nombres cortados arreglados: {sum(cortados.values())}")
    unificar_artistas(discos)
    cambios = juntar_alias(discos)
    print(f"Artistas unidos por alias: {len(cambios)}")
    print(f"Colaboradores sacados del titulo: {sacar_colaborador_del_titulo(discos)}")
    print(f"Titulos cortados completados: {completar_titulos_cortados(discos)}")

    if SALIDA.exists():
        shutil.rmtree(SALIDA)
    (SALIDA / "artista").mkdir(parents=True)

    # 1. datos compactos: lista de tiendas + filas cortas (sin repetir nombres de campos)
    tiendas = sorted({d["tienda"] for d in discos})
    conteo = Counter(d["tienda"] for d in discos)
    TIENDAS_ORDEN = sorted(tiendas, key=lambda t: -conteo[t])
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
    principal = (plantilla.replace("__FECHA__", fecha)
                 .replace("<!--__MENU__-->", menu(""))
                 .replace("<!--__PIE__-->", pie("", TIENDAS_ORDEN, fecha, CONTACTO))
                 .replace("__OG_IMAGEN__", f"{URL}/og.png" if URL else "og.png")
                 .replace("/*__EXTRA_CSS__*/", EXTRA_CSS))
    (SALIDA / "index.html").write_text(principal, encoding="utf-8")
    for a in (CARPETA / "assets").glob("*"):
        shutil.copy(a, SALIDA / a.name)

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
<html lang="es"><head>{cabeza("Todos los artistas con vinilos en disquerías de Buenos Aires | MundoVinilo",
    f"{len(nombres)} artistas con vinilos a la venta en disquerías de Buenos Aires. Elegí uno y compará precios entre tiendas.", "../", f"{URL}/artista/" if URL else "")}</head>
<body><div class="wrap"><header class="top"><a href="../" class="logo-chico">MundoVinilo</a>{menu("../")}</header>
<h1 class="h1-artista">Todos los artistas</h1><p class="bajada">{len(nombres)} artistas con vinilos en las disquerías de Buenos Aires · actualizado el {e(fecha)}</p>
<div class="letras">{bloques}</div>
{pie("../", TIENDAS_ORDEN, fecha, CONTACTO)}</div></body></html>""", encoding="utf-8")

    # las tiendas
    tarjetas = []
    for t in TIENDAS_ORDEN:
        ds = [d for d in discos if d["tienda"] == t]
        usados = sum(1 for d in ds if d.get("usado"))
        tipo = "Nuevos y usados" if 0 < usados < len(ds) else ("Usados" if usados else "Nuevos")
        planilla = "docs.google" in SITIOS_TIENDA.get(t, "")
        tarjetas.append(f'<article class="tienda-card"><h2>{e(t)}</h2>'
                        f'<span class="num"><b>{len(ds):,}</b> vinilos hoy · {tipo}</span>'.replace(",", ".")
                        + f'<span class="num">Desde {plata(min(d["precio"] for d in ds))}</span>'
                        f'<a class="ir" href="{e(SITIOS_TIENDA.get(t, "#"))}" target="_blank" rel="noopener">{"Ver su lista" if planilla else "Ir a su tienda"} →</a></article>')
    (SALIDA / "tiendas").mkdir()
    (SALIDA / "tiendas" / "index.html").write_text(f"""<!doctype html>
<html lang="es"><head>{cabeza("Las disquerías | MundoVinilo", f"Las {len(TIENDAS_ORDEN)} disquerías de Buenos Aires que junta MundoVinilo, con cuántos vinilos tiene cada una hoy.", "../", f"{URL}/tiendas/" if URL else "")}</head>
<body><div class="wrap"><header class="top"><a href="../" class="logo-chico">MundoVinilo</a>{menu("../")}</header>
<h1 class="h1-artista">Las tiendas</h1><p class="bajada">{len(TIENDAS_ORDEN)} disquerías de Buenos Aires, {len(discos):,} vinilos a la venta hoy.</p>
<div class="tiendas-lista">{''.join(tarjetas)}</div>
<p class="bajada">¿Falta tu disquería favorita? Avisame y la sumo.</p>
{pie("../", TIENDAS_ORDEN, fecha, CONTACTO)}</div></body></html>""".replace(f"{len(discos):,}", f"{len(discos):,}".replace(",", ".")), encoding="utf-8")

    (SALIDA / "404.html").write_text(f"""<!doctype html>
<html lang="es"><head>{cabeza("No encontramos esta página | MundoVinilo", "Esta página no existe.", (URL + "/") if URL else "/")}</head>
<body><div class="wrap"><header class="top"><a href="{(URL + "/") if URL else "/"}" class="logo-chico">MundoVinilo</a></header>
<h1 class="h1-artista">Este disco no está en la batea</h1>
<p class="bajada">La página que buscás no existe o cambió de lugar. Puede que el disco se haya vendido.</p>
<a class="volver" href="{(URL + "/") if URL else "/"}">Volver al buscador →</a>
</div></body></html>""", encoding="utf-8")

    # indice para que la pagina principal traduzca ?artista=slug
    (SALIDA / "artistas.json").write_text(json.dumps({slugs[n]: n for n in nombres}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # 4. para Google
    if URL:
        hoy = time.strftime("%Y-%m-%d")
        urls = [f"{URL}/", f"{URL}/artista/", f"{URL}/tiendas/"] + [f"{URL}/artista/{slugs[n]}/" for n in nombres]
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
