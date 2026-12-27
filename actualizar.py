# MundoVinilo - actualizar.py
# Lee la planilla de Insomnio Discos, busca las portadas en Cover Art Archive
# y arma la pagina mundovinilo.html para abrir en el navegador.
#
# Uso:
#   python actualizar.py              -> todo el catalogo (la primera vez tarda, despues usa la memoria)
#   python actualizar.py --limite 100 -> prueba rapida con 100 discos

import argparse, collections, difflib, io, json, re, sys, time, unicodedata
from pathlib import Path

try:
    import requests, openpyxl
    from bs4 import BeautifulSoup
except ImportError:
    sys.exit("Faltan librerias. Corre primero:  python -m pip install requests openpyxl beautifulsoup4")

CARPETA = Path(__file__).parent
MEMORIA = CARPETA / "portadas_memoria.json"   # guarda lo que ya buscamos, para no repetir
SALIDA_JSON = CARPETA / "datos.json"
SALIDA_HTML = CARPETA / "mundovinilo.html"
INSOMNIO_ID = "1FS_xBceVVUJxUxmBKtEIr_kcojcQP2L6"
INSOMNIO_LINK = f"https://docs.google.com/spreadsheets/d/{INSOMNIO_ID}/htmlview"
UA = {"User-Agent": "MundoVinilo/0.1 (proyecto personal de coleccionista)"}


# ---------- 1. Bajar la planilla ----------
def bajar_insomnio():
    urls = [
        f"https://drive.google.com/uc?export=download&id={INSOMNIO_ID}",
        f"https://docs.google.com/spreadsheets/d/{INSOMNIO_ID}/export?format=xlsx",
    ]
    for u in urls:
        try:
            r = requests.get(u, headers=UA, timeout=60)
            if r.ok and r.content[:2] == b"PK":   # un .xlsx empieza con PK
                return openpyxl.load_workbook(io.BytesIO(r.content), read_only=True, data_only=True)
        except requests.RequestException:
            pass
    raise RuntimeError("No pude bajar la planilla de Insomnio. Fijate que el link siga publico.")


# ---------- 2. Separar artista y titulo ----------
EXCL = {'limited','limitado','deluxe','edition','edicion','edición','remaster','remastered','vol','vol.','volume','part','parte','-','–','+'}
STOP = {'the','a','an','of','de','del','la','el','los','las','in','live','en','y','and','&','to','at','on','for','con','un','una','greatest','best','vol.','vol'}
NOMBRES = set("""adrian albert alex alexander andrea andrew andy angel anthony antonio arthur barry ben benny beth betty bette billie billy bobby bonnie brad brian bruce bud buddy burt carl carla carly carol carole cat charles charlie chet chick chris christina christine chuck cindy claudio cliff curtis dan daniel danny dave david dean debbie dee dennis dewey diego don donald donna doris dusty ed eddie edgar elton elvis emma enrique eric erykah etta fats felipe fernando fito florence francis franco frank frankie freddie freddy gary gene george gil gloria grace graham greg gustavo hank harry hector henry herb herbie horace howard hugo ian iggy isaac jack jackie jake james jane janet janis jason jeff jennifer jerry jesse jim jimi jimmy joan joao joaquin joe joel john johnny jon jorge jose joseph josh juan julian julie julio justin karen kate keith kelly ken kenny kevin kim kurt lana laura lauryn lee lenny leo leon leonard liam lily lindsey lionel lisa lonnie lou louis lucas luis luke mac maggie marc marcel marco marcus maria mariah mariano marina mario mark martin marty marvin mary matt max mel melanie michael michel miguel mike miles minoru miranda mitch myles nat natalie nathaniel neal neil nick nicolas nina noel norah olivia omar oscar otis ozzy pablo pat patti paul paula pedro pete peter phil phoebe quincy randy ray rex ricardo richard rick ricky rita robbie robert robin rod rodrigo roger ron ronnie rosa roy ruben ryan sam sammy sandro santiago sara sarah scott sean sergio shirley sid silvio simon sixto sonny stan stephen steve steven stevie sting susana taylor ted terry thomas tim tina tito toby todd tom tommy tony tracy travis troy tyler van victor vince vinicius walter wayne wes whitney willie yann yoko zach brittany
bad blue green die danger king black red white big little lil young dj mc sir dr. mr. st. new old lady last modern my public thee nueva onda sun death power""".split())

def cortar(w):
    for i, t in enumerate(w):
        if t in ('-', '–') or t.startswith('(') or (i > 0 and w[i-1].endswith(':')):
            return w[:i]
    return w

def armar_separador(nombres):
    nxt = collections.defaultdict(set)
    for s in set(nombres):
        w = s.split()
        for k in range(1, min(len(w), 5)):
            t = w[k].lower()
            if t[:1].isalnum() and t not in EXCL:
                nxt[' '.join(w[:k]).lower()].add(t)
    def separar(s):
        w = s.split()
        c = cortar(w)
        best, bd = None, 1
        for k in range(1, min(len(c), 5)):
            if k > 1 and w[k-1].lower() in STOP:
                continue
            d = len(nxt[' '.join(w[:k]).lower()])
            if d >= 2 and d >= bd:
                best, bd = k, d
        if best is None:
            best = 1
        if best == 1 and len(w) >= 3 and w[0].lower() in NOMBRES:
            best = 2
        if best == 1 and (w[0].endswith('.') or w[0].lower() in ('the', 'los', 'las', 'la', 'el')) and len(w) > 2:
            best = 2
        return ' '.join(w[:best]), ' '.join(w[best:])
    return separar

def leer_insomnio(wb):
    def filas(hoja):
        return [r for r in list(wb[hoja].iter_rows(values_only=True))[1:] if r and isinstance(r[0], str) and r[0].strip()]
    vin = filas('VINILOS')
    todos = [r[0].strip() for h in ['VINILOS', 'CD-DVD-BLURAY', 'CASETES'] if h in wb.sheetnames for r in filas(h)]
    separar = armar_separador(todos)
    discos = []
    for r in vin:
        precio, stock = r[1], r[3]
        if not isinstance(precio, (int, float)) or not isinstance(stock, (int, float)) or stock <= 0:
            continue
        nombre = re.sub(r'\s+', ' ', r[0].strip())
        artista, resto = separar(nombre)
        m = re.search(r'\(([^()]*)\)\s*$', resto)
        formato = m.group(1) if m else ''
        titulo = resto[:m.start()].strip() if m else resto
        m2 = re.search(r'\s+[-–]\s+(.*)$', titulo)
        if m2:
            ed = re.sub(r'^(Limitado|Limited|Ltd)\b\s*', '', m2.group(1), flags=re.I).strip()
            formato = ' · '.join(x for x in [ed, formato] if x)
            titulo = titulo[:m2.start()].strip() or titulo
        etiqueta = r[4] if len(r) > 4 and r[4] in ('NUEVO INGRESO', 'OFERTA') else ''
        discos.append({
            "artista": artista, "titulo": titulo, "formato": formato, "precio": int(precio),
            "usado": (len(r) > 5 and r[5] == 'USADO'), "etiqueta": etiqueta.lower(),
            "tienda": "Insomnio Discos", "link": INSOMNIO_LINK, "portada": "",
        })
    return discos


# ---------- 2b. Otras tiendas ----------
def get(url, **kw):
    for intento in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=40, **kw)
            if r.status_code in (429, 503):
                time.sleep(5 * (intento + 1)); continue
            return r
        except requests.RequestException:
            time.sleep(3)
    return None

def guardar_debug(nombre, texto):
    p = CARPETA / f"debug_{nombre}.html"
    p.write_text(texto or "", encoding="utf-8")
    print(f"  (guarde {p.name} para revisar que paso)")

def titulo_lindo(s):
    """'OSCAR PETERSON WEST SIDE STORY' -> 'Oscar Peterson West Side Story' (solo si viene todo en mayusculas)"""
    if s and s.upper() == s and any(c.isalpha() for c in s):
        chicas = {'de','del','la','las','el','los','y','of','the','and','in','on','a','to','for','en','con'}
        def una(i, p):
            if re.search(r'[\d/]', p) or p in ('AC/DC', 'UB40', 'INXS', 'REM', 'R.E.M.', 'U2', 'ABBA', 'KISS', 'BTS', 'TLC', 'XTC', 'NOFX', 'MGMT'):
                return p
            q = p.lower()
            return q if (i and q in chicas) else q[:1].upper() + q[1:]
        return ' '.join(una(i, p) for i, p in enumerate(s.split()))
    return s

def a_numero(txt):
    """'$82.400,00' -> 82400"""
    if txt is None: return None
    m = re.search(r'[\d.,]+', str(txt))
    if not m: return None
    t = m.group(0)
    if ',' in t: t = t.split(',')[0]
    t = t.replace('.', '')
    return int(t) if t.isdigit() else None

def leer_vader():
    """Vader Records: WooCommerce. Solo usados."""
    base = "https://www.vaderrecords.com.ar"
    discos, pagina, total = [], 1, None
    while True:
        r = get(f"{base}/wp-json/wc/store/v1/products", params={"per_page": 100, "page": pagina})
        if r is None or r.status_code != 200:
            if pagina == 1:
                print(f"  Vader: no respondio la API (codigo {getattr(r, 'status_code', 'sin respuesta')}).")
            elif total and pagina <= total:
                raise RuntimeError(f"Vader se corto en la pagina {pagina} de {total}")
            break
        try:
            items = r.json()
        except ValueError:
            print(f"  Vader: la respuesta no son datos: {r.text[:120]!r}")
            if pagina > 1: raise RuntimeError("Vader devolvio algo raro a mitad de camino")
            break
        if total is None:
            try: total = int(r.headers.get("X-WP-TotalPages", 0)) or None
            except ValueError: total = None
        if not items: break
        for p in items:
            if not p.get("is_in_stock", True): continue
            nombre = BeautifulSoup(p.get("name", ""), "html.parser").get_text().strip()
            pr = p.get("prices", {})
            try:
                precio = int(pr.get("price", 0)) // (10 ** int(pr.get("currency_minor_unit", 0)))
            except (TypeError, ValueError):
                continue
            if not precio: continue
            partes = re.split(r'\s+[–—-]\s+', nombre, maxsplit=1)
            artista, titulo = (partes[0], partes[1]) if len(partes) == 2 else ("", nombre)
            img = (p.get("images") or [{}])[0]
            cats = ' '.join(c.get("name", "") for c in p.get("categories", []))
            if re.search(r'\bCDs?\b', nombre + ' ' + cats) and not re.search(r'vinilo|lp', (nombre + ' ' + cats).lower()):
                continue
            discos.append({"artista": artista.strip(), "titulo": titulo.strip(), "formato": "", "precio": precio,
                           "usado": True, "etiqueta": "", "tienda": "Vader Records",
                           "link": p.get("permalink", base), "portada": img.get("src") or img.get("thumbnail") or ""})
        pagina += 1
        time.sleep(0.5)
    return discos

GRADO_RE = re.compile(r'^\s*\(\s*((?:M|NM|M-|EX\+?|VG\+{0,2}|VG|G\+?|F|P|SEALED|NUEVO)(?:\s*(?:or|o|/)\s*(?:M|NM|M-|EX\+?|VG\+{0,2}|G\+?))?)\s*\)\s*', re.I)

def _msml_armar(nombre, cats, precio, link, img):
    """Arma un disco de MuzikSavedMyLife a partir del nombre crudo. Devuelve None si no es vinilo."""
    texto = (nombre + ' ' + cats).lower()
    if re.search(r'preventa|pre-?order|equipo|accesorio|indumentaria|remera|buzo|bolsa|slipmat|aguja|cápsula|capsula|bandeja|tocadisco|parlante|auricular|limpia|funda|gift|regalo', texto):
        return None
    if re.search(r'\bcds?\b|cassette|\bk7\b|dvd|blu-?ray', texto) and not re.search(r'vinilo|\blp\b|12"|7"|12″|7″', texto):
        return None
    grado = ""
    m = GRADO_RE.match(nombre)
    if m:
        grado = m.group(1).upper().replace(' OR ', '/').replace(' O ', '/')
        nombre = nombre[m.end():]
    usado = bool(grado) and grado not in ("M", "SEALED", "NUEVO")
    formato = ""
    fm = re.search(r'\((vinilo[^)]*|[^)]*\bLP\b[^)]*)\)\s*$', nombre, re.I)
    if fm:
        formato = fm.group(1).strip()
        nombre = nombre[:fm.start()].strip()
    if usado:
        formato = (formato + " · " if formato else "") + "estado " + grado
    partes = re.split(r'\s+[–—-]\s+', nombre, maxsplit=1)
    artista, titulo = (partes[0], partes[1]) if len(partes) == 2 else ("", nombre)
    return {"artista": artista.strip(), "titulo": titulo.strip(), "formato": formato, "precio": precio,
            "usado": usado, "etiqueta": "", "tienda": "Muzik Saved My Life", "link": link, "portada": img}

def leer_msml():
    """Muzik Saved My Life (Colegiales): WooCommerce. (M) = nuevo; EX/VG+/NM etc = usado."""
    base = "https://muziksavedmylife.com"
    discos, pagina, total = [], 1, None
    while pagina < 200:
        r = get(f"{base}/wp-json/wc/store/v1/products", params={"per_page": 100, "page": pagina})
        if r is None or r.status_code != 200:
            if total and pagina <= total:
                raise RuntimeError(f"MSML se corto en la pagina {pagina} de {total}")
            break
        try:
            items = r.json()
        except ValueError:
            print(f"  MSML: la respuesta no son datos: {r.text[:120]!r}")
            if pagina > 1: raise RuntimeError("MSML devolvio algo raro a mitad de camino")
            break
        if total is None:
            try: total = int(r.headers.get("X-WP-TotalPages", 0)) or None
            except ValueError: total = None
        if not isinstance(items, list) or not items: break
        for p in items:
            if not p.get("is_in_stock", True) or p.get("is_purchasable") is False: continue
            nombre = BeautifulSoup(p.get("name", ""), "html.parser").get_text().strip()
            pr = p.get("prices", {})
            try:
                precio = int(pr.get("price", 0)) // (10 ** int(pr.get("currency_minor_unit", 0)))
            except (TypeError, ValueError):
                continue
            if not precio: continue
            img = (p.get("images") or [{}])[0]
            cats = ' '.join(c.get("name", "") for c in p.get("categories", []))
            grado_cat = next((c.get("name", "").strip() for c in p.get("categories", []) if re.fullmatch(r"\(.+\)", c.get("name", "").strip())), "")
            if grado_cat and not GRADO_RE.match(nombre):
                nombre = grado_cat + " " + nombre        # la tienda pone el estado como categoria
            d = _msml_armar(nombre, cats, precio, p.get("permalink", base), img.get("src") or img.get("thumbnail") or "")
            if d: discos.append(d)
        pagina += 1
        time.sleep(0.5)
    if discos or pagina > 2:
        return discos
    # Plan B: leer la tienda pagina por pagina
    print("  MSML: la API no respondio, leo la tienda pagina por pagina...")
    pagina = 1
    while pagina < 300:
        r = get(f"{base}/shop/page/{pagina}/" if pagina > 1 else f"{base}/shop/")
        if r is None or r.status_code != 200: break
        sopa = BeautifulSoup(r.text, "html.parser")
        prods = sopa.select("li.product, div.product.type-product")
        if not prods:
            if pagina == 1: guardar_debug("msml", r.text)
            break
        for li in prods:
            if "outofstock" in (li.get("class") or []): continue
            t = li.select_one(".woocommerce-loop-product__title, h2, h3")
            if not t: continue
            precio_el = li.select_one(".price ins bdi") or li.select_one(".price bdi")
            precio = a_numero(precio_el.get_text()) if precio_el else 0
            if not precio: continue
            a = li.select_one("a[href*='/product/']")
            im = li.select_one("img")
            src = ""
            if im: src = im.get("data-src") or im.get("data-lazy-src") or im.get("src") or ""
            cats = ' '.join(c for c in (li.get("class") or []) if c.startswith("product_cat-"))
            d = _msml_armar(t.get_text(" ", strip=True), cats.replace("-", " "), precio, a["href"] if a else base, src)
            if d: discos.append(d)
        pagina += 1
        time.sleep(0.5)
    return discos

def leer_tiendanube(listado, tienda, dominio, solo_vinilos=False):
    """Lee el listado de una tienda Tiendanube pagina por pagina. Devuelve el nombre crudo de cada producto."""
    discos, vistos, pagina, vacias = [], set(), 1, 0
    while pagina < 2000:
        r = get(listado, params={"page": pagina})
        if r is None and pagina > 1:
            raise RuntimeError(f"{tienda}: se corto la conexion en la pagina {pagina}")
        if r is None or r.status_code != 200:
            if pagina > 1 and r is not None and r.status_code != 404:
                raise RuntimeError(f"{tienda}: la pagina {pagina} respondio {r.status_code}")
            break
        soup = BeautifulSoup(r.text, "html.parser")
        items = soup.select(".js-item-product, [data-product-id]")
        nuevos = 0
        for it in items:
            a = it.select_one('a[href*="/productos/"]')
            if not a: continue
            link = a["href"].split("?")[0]
            if link.startswith("/"): link = dominio + link
            if link in vistos: continue
            vistos.add(link)
            nombre_el = it.select_one(".js-item-name, .item-name, [class*=item-name]")
            nombre = (nombre_el.get_text(" ", strip=True) if nombre_el else a.get("title") or a.get_text(" ", strip=True)).strip()
            precio, disponible, img_var = None, True, ""
            var_el = it if it.has_attr("data-variants") else it.select_one("[data-variants]")
            if var_el is not None:
                try:
                    vs = json.loads(var_el["data-variants"])
                    if vs:
                        precio = int(vs[0].get("price_number") or 0) or None
                        disponible = any(v.get("available", True) for v in vs)
                        img_var = vs[0].get("image_url") or ""
                except (ValueError, TypeError, KeyError):
                    pass
            if precio is None:
                precio_el = it.select_one(".js-price-display") or it.select_one(".item-price, [class*=price]")
                numeros = [a_numero(x) for x in re.findall(r'\$\s*[\d.,]+', precio_el.get_text()) ] if precio_el else []
                numeros = [x for x in numeros if x]
                precio = max(numeros) if numeros else None
                sin_stock = it.select_one(".label-no-stock")
                disponible = not (sin_stock and sin_stock.get_text(strip=True))
            if not precio or not disponible:
                continue
            if solo_vinilos and not re.search(r'vinilo|\blp\b|\dxlp', nombre, re.I):
                continue
            img = it.select_one("img")
            src = img_var
            if src.startswith("//"): src = "https:" + src
            if not src and img:
                src = img.get("data-srcset") or img.get("srcset") or img.get("data-src") or img.get("src") or ""
                src = src.split(",")[0].strip().split(" ")[0]
                if src.startswith("//"): src = "https:" + src
            autor_el = it.select_one(".item-author")
            oferta = bool(re.search(r'\d+\s*%\s*OFF', it.get_text(" ")))
            discos.append({"nombre": nombre, "autor": autor_el.get_text(" ", strip=True) if autor_el else "", "oferta": oferta,
                           "artista": "", "titulo": "", "formato": "",
                           "precio": precio, "usado": False, "etiqueta": "", "tienda": tienda,
                           "link": link, "portada": src if src.startswith("http") else ""})
            nuevos += 1
        if nuevos == 0:
            vacias += 1
            if pagina == 1:
                print(f"  {tienda}: no encontre discos en la pagina.")
                guardar_debug(tienda.split()[0].lower(), r.text)
            if vacias >= 2:
                print(f"  {tienda}: corte en la pagina {pagina} (dos paginas seguidas sin discos).")
                break
        else:
            vacias = 0
        if pagina % 20 == 0:
            print(f"  {tienda}: {len(discos)} discos leidos...")
        pagina += 1
        time.sleep(1)
    return discos

def leer_maniac():
    """Maniac Records: Tiendanube, categoria Vinilo. Nombres tipo 'ARTISTA TITULO VINILO'."""
    discos = leer_tiendanube("https://www.maniacrecords.com.ar/musica/vinilo/", "Maniac Records", "https://www.maniacrecords.com.ar")
    for d in discos:
        d["nombre"] = re.sub(r'\s+(EDICION\s+)?(\d+\s+VINILOS|VINILOS?)(\s+COLOR)?\s*$', '', d["nombre"], flags=re.I).strip()
    return discos

def leer_exit():
    """Exit Music Records: Tiendanube propia. Nombres tipo 'Artista - Titulo Vinilo Nuevo 1xLP'."""
    discos = leer_tiendanube("https://www.exitmusicrecords.com.ar/productos/", "Exit Music Records",
                             "https://www.exitmusicrecords.com.ar", solo_vinilos=True)
    for d in discos:
        n = d.pop("nombre")
        m = re.search(r'\s*\b(Vinilo|LP|\dx?LP)\b.*$', n, flags=re.I)
        formato = ""
        if m:
            formato = re.sub(r'\b(Vinilo|Nuevo|Nueva)\b', '', m.group(0), flags=re.I)
            formato = re.sub(r'\s+', ' ', formato).strip(' -·')
            n = n[:m.start()].strip(' -–')
        partes = re.split(r'\s+[–—-]\s+', n, maxsplit=1)
        if len(partes) == 2:
            d["artista"], d["titulo"] = partes[0].strip(), partes[1].strip()
        else:
            d["nombre"] = n          # se separa despues con los artistas conocidos
        d["formato"] = formato
    return discos

def leer_yenny():
    """Yenny / El Ateneo: Tiendanube, filtro de formato 'Lp Vinilo'. El artista viene aparte y con el apellido primero."""
    discos = leer_tiendanube("https://www.yenny-elateneo.com/musica/?m_formato=Lp%20Vinilo", "Yenny / El Ateneo",
                             "https://www.yenny-elateneo.com")
    for d in discos:
        n = d.pop("nombre")
        formato = ""
        m = re.search(r'\(([^)]*(?:vinyl|vinilo|color|lp|edici|deluxe)[^)]*)\)\s*$', n, re.I)
        if m:
            formato = titulo_lindo(m.group(1).strip())
            n = n[:m.start()].strip()
        d["titulo"] = titulo_lindo(n.strip())
        d["artista"] = d.pop("autor", "").strip() or ""
        d["formato"] = formato
        d["etiqueta"] = "OFERTA" if d.pop("oferta", False) else ""
        d["usado"] = False
    return discos

def dar_vuelta_apellidos(discos, conocidos):
    """'Garcia Charly' -> 'Charly García' cuando otra tienda ya lo tiene escrito al derecho."""
    mapa = {}
    for c in conocidos:
        mapa.setdefault(_norm(c), c)
    for d in discos:
        a = d["artista"]
        if not a or _norm(a) in mapa:
            if a: d["artista"] = mapa[_norm(a)]
            continue
        p = a.split()
        for k in (1, 2):
            if len(p) > k:
                cand = " ".join(p[-k:] + p[:-k])
                if _norm(cand) in mapa:
                    d["artista"] = mapa[_norm(cand)]
                    break
    return discos

MOJIBAKE = {"Ì": "í", "È": "é", "Û": "ó", "Ò": "ñ", "¡": "Á", "·": "á", "Ó": "ó", "˙": "ú", "Ë": "è"}

def _lef_formato(n):
    """Saca de la cola las palabras de formato y las devuelve aparte."""
    m = re.search(r"\s*[-/(]?\s*\b(vinilos?|vinyl|lp|single|simple|doble|nuevo|importado|nacional|gatefold|estandar|estándar|edici[oó]n|reedici[oó]n)\b.*$", n, re.I)
    if not m or m.start() < 3:
        return n, ""
    cola = m.group(0)
    formato = re.sub(r"\b(vinilos?|vinyl|nuevo|nueva)\b", "", cola, flags=re.I)
    formato = re.sub(r"[\s\-/()]+", " ", formato).strip()
    formato = re.sub(r"\blp\b", "LP", formato, flags=re.I)
    formato = " ".join(formato.split()[:4])
    return n[:m.start()].strip(" -/"), formato

def leer_lef():
    """LEF Casa de Música: Tiendanube sin data-variants; nombres desprolijos tipo 'Vinilo Artista Titulo' o 'Artista - Titulo Vinilo Nuevo'."""
    discos = leer_tiendanube("https://lefcasademusica.com/vinilo/", "LEF Casa de Música", "https://lefcasademusica.com")
    salida = []
    for d in discos:
        n = d.pop("nombre")
        for mal, bien in MOJIBAKE.items():
            n = n.replace(mal, bien)
        if re.search(r"\b(cds?|cassette|dvd|blu-?ray|bandeja|púa|cuerdas?)\b", n, re.I) and not re.search(r"vinilo|\blp\b", n, re.I):
            continue
        d["oferta"] = d.get("oferta", False)
        n = re.sub(r"^\s*vinilos?\s*(simple|doble|negro)?\s*[-–]?\s*", "", n, flags=re.I)
        n, formato = _lef_formato(n)
        d["formato"] = formato[:1].upper() + formato[1:]
        partes = re.split(r"\s*[–—-]\s+|\s+[–—-]\s*", n, maxsplit=1)
        if len(partes) == 2 and partes[0] and partes[1]:
            d["artista"], d["titulo"] = partes[0].strip(), partes[1].strip(" -")
        else:
            d["nombre"] = n          # se separa despues con los artistas conocidos
        d["usado"] = False
        d["etiqueta"] = "OFERTA" if d.pop("oferta", False) else ""
        salida.append(d)
    return salida

def corregir_invertidos(discos, conocidos):
    """'Atlantic Crossing - Rod Stewart' -> si la segunda parte es un artista conocido y la primera no, los da vuelta."""
    k = {_norm(c) for c in conocidos if c}
    for d in discos:
        if d.get("artista") and _norm(d["titulo"]) in k and _norm(d["artista"]) not in k:
            d["artista"], d["titulo"] = d["titulo"], d["artista"]
    return discos

def _es_mayus(t):
    letras = [c for c in t if c.isalpha()]
    return bool(letras) and all(c.isupper() for c in letras) or (not letras and any(c.isdigit() for c in t))

def _guilles_partir(nombre):
    """'LP ART BLAKEY and THE JAZZ MESSENGERS Free for all Blue Note' -> artista en mayusculas, titulo, formato."""
    n = re.sub(r"^\s*LP\s+", "", nombre.strip())
    formato = []
    for pat, txt in ((r"\(?\bdoble\b\)?", "Doble"), (r"\(?\btriple\b\)?", "Triple"), (r"\bIMPORTADO\b", "Importado"),
                     (r"\(?\bLa Naci[oó]n\b\)?", "Ed. La Nación"), (r"\(?\bClar[ií]n\b\)?", "Ed. Clarín")):
        if re.search(pat, n, re.I):
            formato.append(txt)
            n = re.sub(pat, "", n, flags=re.I)
    n = re.sub(r"\(\s*\)", "", n)
    n = re.sub(r"\s+", " ", n).strip(" -")
    t = n.split()
    i = 0
    while i < len(t):
        w = t[i]
        if _es_mayus(w):
            if len(w) == 1 and w in "AI" and i > 0 and i + 1 < len(t) and not _es_mayus(t[i + 1]):
                break
            i += 1
        elif w.lower() in ("and", "y", "&", "de", "the") and i > 0 and i + 1 < len(t) and _es_mayus(t[i + 1]):
            i += 1
        else:
            break
    if i == len(t) and len(t) > 1:
        i = len(t) - 1          # todo en mayusculas: el ultimo pedazo es el titulo
    if i == 0:
        return "", titulo_lindo(n), " · ".join(formato)
    artista = " ".join(t[:i])
    artista = titulo_lindo(artista) if artista.upper() == artista else " ".join(titulo_lindo(x) if _es_mayus(x) else x for x in t[:i])
    return artista, " ".join(t[i:]), " · ".join(formato)

def leer_jarana():
    """Jarana Records (Palermo): WooCommerce en catalogo.jaranarecords.com.ar. Nombres 'Artista – Titulo (formato)'."""
    base = "https://catalogo.jaranarecords.com.ar"
    discos, pagina, total = [], 1, None
    while pagina < 200:
        r = get(f"{base}/wp-json/wc/store/v1/products", params={"per_page": 100, "page": pagina})
        if r is None or r.status_code != 200:
            if total and pagina <= total:
                raise RuntimeError(f"Jarana se corto en la pagina {pagina} de {total}")
            break
        try:
            items = r.json()
        except ValueError:
            print(f"  Jarana: la respuesta no son datos: {r.text[:120]!r}")
            if pagina > 1: raise RuntimeError("Jarana devolvio algo raro a mitad de camino")
            break
        if total is None:
            try: total = int(r.headers.get("X-WP-TotalPages", 0)) or None
            except ValueError: total = None
        if not isinstance(items, list) or not items:
            break
        for p in items:
            if not p.get("is_in_stock", True) or p.get("is_purchasable") is False:
                continue
            nombre = BeautifulSoup(p.get("name", ""), "html.parser").get_text().strip()
            cats = " ".join(BeautifulSoup(c.get("name", ""), "html.parser").get_text() for c in p.get("categories", []))
            if re.search(r"\b(cds?|cassette|dvd|bandeja|p[uú]a|accesorio|remera|gift ?card)\b", nombre + " " + cats, re.I) \
                    and not re.search(r"vinilo|\blp\b", nombre, re.I):
                continue
            pr = p.get("prices", {})
            try:
                precio = int(pr.get("price", 0)) // (10 ** int(pr.get("currency_minor_unit", 0)))
            except (TypeError, ValueError):
                continue
            if not precio or precio < 1000:
                continue
            usado = bool(re.search(r"\busad[oa]s?\b|\bused\b", nombre + " " + cats, re.I))
            formato = ""
            m = re.search(r"\(([^)]*(?:vinilo|lp|edici[oó]n|color|180|gatefold|deluxe|remaster)[^)]*)\)\s*$", nombre, re.I)
            if m:
                formato = m.group(1).strip()
                nombre = nombre[:m.start()].strip()
            partes = re.split(r"\s+[–—-]\s+", nombre, maxsplit=1)
            artista, titulo = (partes[0], partes[1]) if len(partes) == 2 else ("", nombre)
            img = (p.get("images") or [{}])[0]
            discos.append({"artista": artista.strip(), "titulo": titulo.strip(), "formato": formato, "precio": precio,
                           "usado": usado, "etiqueta": "OFERTA" if p.get("on_sale") else "", "tienda": "Jarana Records",
                           "link": p.get("permalink", base), "portada": img.get("src") or img.get("thumbnail") or ""})
        pagina += 1
        time.sleep(0.5)
    return discos

ESTADO_RE = re.compile(r"\b(M|NM|M-|EX\+?|VG\+{0,2}|G\+?)\s*/\s*(M|NM|M-|EX\+?|VG\+{0,2}|G\+?)\b|\b(M|NM|EX\+?|VG\+{0,2})\b")
ORIGEN_RE = re.compile(r"\b(Arg|UK|US|USA|EU|Jap|Japon|Ger|Bra|Bras|Esp|Ita|Fra|Can|Hol|Mex)\b\.?", re.I)

def leer_abraxas():
    """Abraxas Discos (Galeria 5ta Avenida): WooCommerce, solo la categoria VINILOS.
    El nombre viene 'Titulo Artista' (el artista al final) y el estado en la descripcion ('Arg EX/EX')."""
    base = "https://abraxasdiscos.com.ar"
    r = get(f"{base}/wp-json/wc/store/v1/products/categories", params={"per_page": 100})
    cat = None
    try:
        cat = next((c["id"] for c in r.json() if re.search(r"vinil", c.get("name", ""), re.I)), None)
    except (AttributeError, ValueError, TypeError):
        pass
    if not cat:
        print("  Abraxas: no encontre la categoria de vinilos.")
        return []
    discos, pagina, total = [], 1, None
    while pagina < 100:
        r = get(f"{base}/wp-json/wc/store/v1/products", params={"per_page": 100, "page": pagina, "category": cat})
        if r is None or r.status_code != 200:
            if total and pagina <= total:
                raise RuntimeError(f"Abraxas se corto en la pagina {pagina} de {total}")
            break
        try:
            items = r.json()
        except ValueError:
            if pagina > 1: raise RuntimeError("Abraxas devolvio algo raro a mitad de camino")
            break
        if total is None:
            try: total = int(r.headers.get("X-WP-TotalPages", 0)) or None
            except ValueError: total = None
        if not items:
            break
        for p in items:
            if not p.get("is_in_stock", True):
                continue
            nombre = BeautifulSoup(p.get("name", ""), "html.parser").get_text(" ").strip()
            if re.search(r"\sCD(\s+doble)?\s", nombre) and not re.search(r"(?i)vinii?lo", nombre):
                continue                                   # CD colado en la categoria de vinilos
            extra = []
            m_sep = re.search(r"(?i)[\s-]+vinii?los?(\s+doble)?(\s+12[″\"])?\s*", nombre)
            m_dash = re.search(r"\s*[–-]\s+", nombre)
            artista = titulo = ""
            if m_sep and m_sep.start() > 0:
                titulo, artista = nombre[:m_sep.start()], nombre[m_sep.end():]
                if m_sep.group(1): extra.append("Doble")
                if m_sep.group(2): extra.append('12"')
            elif m_dash:
                titulo, artista = nombre[:m_dash.start()], nombre[m_dash.end():]
            artista = re.sub(r"\s*\(ex [^)]*\)", "", artista).strip(" -–,")
            titulo = titulo.strip(" -–,")
            desc = BeautifulSoup((p.get("short_description") or "") + " " + (p.get("description") or ""), "html.parser").get_text(" ")
            pr = p.get("prices", {})
            try:
                precio = int(pr.get("price", 0)) // (10 ** int(pr.get("currency_minor_unit", 0)))
            except (TypeError, ValueError):
                continue
            if not precio:
                continue
            nuevo = bool(re.search(r"\b(nuevo|sellado|sealed)\b", desc + " " + nombre, re.I))
            m = ESTADO_RE.search(desc)
            estado = (m.group(0).replace(" ", "") if m else "")
            org = ORIGEN_RE.search(desc)
            formato = " · ".join(x for x in extra + [org.group(1).capitalize() if org else "", f"estado {estado}" if estado and not nuevo else ""] if x)
            img = (p.get("images") or [{}])[0]
            d = {"artista": artista, "titulo": titulo or artista} if artista else {"nombre": nombre}
            if artista and re.fullmatch(r"(?i)idem|id\.?", artista):
                d = {"artista": titulo, "titulo": titulo}
            if artista and re.fullmatch(r"(?i)soundtrack|banda de sonido|ost", artista):
                d = {"artista": "Soundtrack", "titulo": titulo}
            discos.append({**d, "formato": formato, "precio": precio,
                           "usado": not nuevo, "etiqueta": "OFERTA" if p.get("on_sale") else "", "tienda": "Abraxas Discos",
                           "link": p.get("permalink", base), "portada": img.get("src") or img.get("thumbnail") or ""})
        pagina += 1
        time.sleep(0.5)
    return discos

def separar_por_final(discos, conocidos):
    """Para tiendas que ponen 'TITULO ARTISTA' (el artista al final): busca el artista conocido mas largo al final.
    Si no lo conoce ninguna otra tienda, prueba con nombres de pila ('First Take Roberta Flack')."""
    nz = lambda t: _norm((t or "").replace("&", " and "))
    finales = sorted({c.strip(" ,;-") for c in conocidos if c and len(c.strip()) > 2}, key=len, reverse=True)
    por_ultima = collections.defaultdict(list)
    for c in finales:
        for variante in {c, re.sub(r"(?i)^the\s+", "", c)}:
            v = nz(variante)
            if v:
                por_ultima[v.split()[-1]].append((v, c))
    for k in por_ultima:
        por_ultima[k].sort(key=lambda t: len(t[0]), reverse=True)
    for d in discos:
        n = d.pop("nombre", "").strip(" ,;-")
        w = n.split()
        nn = nz(n)
        art, tit = "", n
        for v, c in por_ultima.get(nn.split()[-1] if nn else "", []):
            if nn == v:
                art, tit = c, c; break
            if nn.endswith(" " + v):
                # cuantas palabras del nombre original ocupa el artista
                for k in range(1, len(w)):
                    if nz(" ".join(w[-k:])) == v:
                        art, tit = c, " ".join(w[:-k]).strip(" -,"); break
                if art: break
        if not art and len(w) >= 3:
            for k in (3, 2):                                   # '... Maria Elena Walsh', '... Roberta Flack'
                if len(w) > k and w[-k].lower().strip(".,") in NOMBRES:
                    art, tit = " ".join(w[-k:]), " ".join(w[:-k]).strip(" -,"); break
        if not art:
            mitad = len(w) // 2                                 # 'Boston Boston', 'Soda Stereo Soda Stereo'
            if len(w) % 2 == 0 and nz(" ".join(w[:mitad])) == nz(" ".join(w[mitad:])):
                art = tit = " ".join(w[mitad:])
        tit = re.sub(r"(?i)\s+the$", "", (tit or n).strip())           # 'Zenyatta Mondatta The' (Police)
        conocido = art in finales
        d["artista"] = art.strip(" ,;-") if conocido else titulo_lindo(art.strip(" ,;-"))
        d["titulo"] = titulo_lindo(tit)
    return discos

CUEVA_FORMATO = re.compile(
    r"(?i)[\s\-–/,:]*\b(2\s*x\s*lp|2\s*lp|2\s*vinilos|vinilos?|lp|single|simple)\b.*$")

def _cueva_limpiar(t):
    """'Amelita Baltar - La Bicicleta Vinilo Simple Impecable Estándar' -> ('Amelita Baltar - La Bicicleta', ['Simple'])."""
    t = re.sub(r"\s+", " ", (t or "").replace("La Cueva Musical", " ")).strip(" ,-–/")
    extra = []
    m = CUEVA_FORMATO.search(t)
    cola = ""
    if m:
        cola, t = t[m.start():], t[:m.start()]
    if re.search(r"(?i)\b(simple|single|vinilo 7)\b", cola): extra.append("Simple")
    if re.search(r"(?i)\b(doble|2\s*x\s*lp|2\s*lp|2\s*vinilos)\b", cola): extra.append("Doble")
    if re.search(r"(?i)\bimportado\b|\busa\b|\buk\b|\beurope\b|\bjap", cola): extra.append("Importado")
    t = re.sub(r"(?i)\s*\bestándar\b\s*$", "", t).strip(" ,-–/:")
    return t, extra

PALABRAS_SUELTAS = {"the", "rock", "los", "las", "el", "la", "lo", "varios", "pop", "jazz", "tango", "soul", "disco",
                    "folk", "blues", "lp", "vinilo", "musica", "orquesta", "coro", "best", "hits", "exitos"}

def leer_cueva():
    """La Cueva Musical (Esmeralda 494): su web tiene una API propia con todo el catalogo (espejo de su cuenta de Mercado Libre).
    Solo vinilos en stock. Los nombres vienen 'Artista - Titulo - Vinilo Lp ...'."""
    base = "https://lacuevamusical.com.ar"
    discos, pagina, total = [], 1, None
    while pagina < 200:
        r = get(f"{base}/api/products", params={"page": pagina, "limit": 100, "status": "instock", "category": "fmt:vinilo"})
        if r is None or r.status_code != 200:
            if total and pagina <= total:
                raise RuntimeError(f"La Cueva se corto en la pagina {pagina} de {total}")
            break
        try:
            j = r.json()
        except ValueError:
            if pagina > 1: raise RuntimeError("La Cueva devolvio algo raro a mitad de camino")
            break
        total = j.get("pages") or total
        items = j.get("products") or []
        if not items:
            break
        for p in items:
            if p.get("format") != "vinilo" or (p.get("available_quantity") or 0) < 1:
                continue
            try:
                precio = int(float(p.get("price") or 0))
            except (TypeError, ValueError):
                continue
            if not precio or p.get("currency", "ARS") != "ARS":
                continue
            limpio, extra = _cueva_limpiar(p.get("title"))
            if not limpio:
                continue
            partes = re.split(r"\s+[-–]\s*|\s*[-–]\s+|\s*:\s+", limpio, maxsplit=1)
            d = {"artista": partes[0].strip(), "titulo": partes[1].strip(" -–/")} if len(partes) == 2 and partes[1].strip() else {"nombre": limpio}
            img = (p.get("thumbnail") or "").replace("http://", "https://")
            img = re.sub(r"-[IV]\.(webp|jpg)$", r"-O.\1", img)
            discos.append({**d, "formato": " · ".join(extra), "precio": precio,
                           "usado": p.get("condition") != "new", "etiqueta": "", "tienda": "La Cueva Musical",
                           "link": f"{base}/producto.html?id={p.get('id')}", "portada": img})
        if total and pagina >= total:
            break
        pagina += 1
        time.sleep(0.4)
    return discos

def leer_discosdeoro():
    """Discos de Oro (Bajo de San Isidro): WooCommerce, categoria 'Vinilos'. Nombres 'Artista – Titulo (formato)';
    nuevo o usado viene como categoria ('Nuevo' / 'Usado')."""
    base = "https://discosdeoro.com"
    r = get(f"{base}/wp-json/wc/store/v1/products/categories", params={"per_page": 100})
    try:
        cat = next(c["id"] for c in r.json() if BeautifulSoup(c.get("name", ""), "html.parser").get_text().strip().lower() == "vinilos")
    except (AttributeError, ValueError, TypeError, StopIteration):
        print("  Discos de Oro: no encontre la categoria Vinilos.")
        return []
    discos, pagina, total = [], 1, None
    while pagina < 100:
        r = get(f"{base}/wp-json/wc/store/v1/products", params={"per_page": 100, "page": pagina, "category": cat})
        if r is None or r.status_code != 200:
            if total and pagina <= total:
                raise RuntimeError(f"Discos de Oro se corto en la pagina {pagina} de {total}")
            break
        try:
            items = r.json()
        except ValueError:
            if pagina > 1: raise RuntimeError("Discos de Oro devolvio algo raro a mitad de camino")
            break
        if total is None:
            try: total = int(r.headers.get("X-WP-TotalPages", 0)) or None
            except ValueError: total = None
        if not isinstance(items, list) or not items:
            break
        for p in items:
            if not p.get("is_in_stock", True) or p.get("is_purchasable") is False:
                continue
            nombre = BeautifulSoup(p.get("name", ""), "html.parser").get_text().strip()
            cats = [BeautifulSoup(c.get("name", ""), "html.parser").get_text().strip() for c in p.get("categories", [])]
            pr = p.get("prices", {})
            try:
                precio = int(pr.get("price", 0)) // (10 ** int(pr.get("currency_minor_unit", 0)))
            except (TypeError, ValueError):
                continue
            if not precio or precio < 1000:
                continue
            formato = []
            m = re.search(r"\(([^)]*)\)\s*$", nombre)
            if m and re.search(r"(?i)lp|vinilo|edici|color|box|limit|7|12|180|deluxe|gatefold", m.group(1)):
                formato.append(m.group(1).strip())
                nombre = nombre[:m.start()].strip()
            for c in cats:
                if re.match(r'7"|7”|10"|10”|12” \(Maxis\)', c.replace("&#8221;", "”")):
                    formato.append(c.split(" ")[0].replace("”", '"'))
            partes = re.split(r"\s+[–—-]\s+", nombre, maxsplit=1)
            if len(partes) != 2:
                continue
            img = (p.get("images") or [{}])[0]
            discos.append({"artista": partes[0].strip(), "titulo": partes[1].strip(), "formato": " · ".join(formato),
                           "precio": precio, "usado": "Usado" in cats and "Nuevo" not in cats,
                           "etiqueta": "OFERTA" if p.get("on_sale") else "", "tienda": "Discos de Oro",
                           "link": p.get("permalink", base), "portada": img.get("src") or img.get("thumbnail") or ""})
        pagina += 1
        time.sleep(0.5)
    return discos

PLAZA_FORMATO = re.compile(r"(?i)\s*[-–]?\s*\(?\b(\d\s*x?\s*lp'?s?|lp'?s?|clear\s+vinyl|vinilos?|vinyl|box\s*set|est[aá]ndar|edic(\.|i[oó]n)?|importado|definitive|deluxe)\b.*$")

def leer_plaza():
    """Plaza Musica (Abasto, Dot Baires, Unicenter...): Tiendanube. Nombres 'Artista - Titulo - 2 Lp Edic. 2024',
    a veces sin guion ('Nirvana Live At The Paramount 2 Lps Vinyl'): esos se separan despues con artistas conocidos."""
    discos = leer_tiendanube("https://www.plazamusica.ar/vinilos/", "Plaza Música", "https://www.plazamusica.ar")
    for d in discos:
        n = re.sub(r"\s*\((vinilo|vinyl|lp)\)", " ", d.pop("nombre"), flags=re.I)
        n = re.sub(r"(?i)^\s*vinilos?\s+", "", n)                 # 'VINILO CREAM - WHEELS OF FIRE - 2LP'
        n = re.sub(r"\s+[–—-]\s*$", "", n.strip())
        n = re.sub(r"[\s.\-–]+$", "", n).strip()
        m = PLAZA_FORMATO.search(n)
        if m and m.start() > 3:
            d["formato"] = re.sub(r"\s+", " ", m.group(0)).strip(" -–.")
            n = n[:m.start()].strip(" -–.")
        partes = re.split(r"\s+[–—-]\s+", n, maxsplit=1)
        if len(partes) == 2 and partes[1].strip():
            d["artista"], d["titulo"] = titulo_lindo(partes[0].strip()), titulo_lindo(partes[1].strip())
        else:
            d["nombre"] = titulo_lindo(n)
    return discos

def _mezcalito_estado(html):
    m = re.search(r'<script[^>]*id="[^"]*state[^"]*"[^>]*>([\s\S]*?)</script>', html)
    if not m:
        return None
    t = m.group(1)
    try:
        return json.loads(t)
    except ValueError:
        t = t.replace("&q;", '"').replace("&s;", "'").replace("&l;", "<").replace("&g;", ">").replace("&a;", "&")
        return json.loads(t)

def leer_mezcalito():
    """Mezcalito Records (Villa Urquiza): TiendaNegocio. Cada pagina trae los productos en un JSON del server.
    Nombres 'TITULO - Artista'."""
    base = "https://mezcalitorecords.com.ar"
    discos, vistos, pagina = [], set(), 1
    while pagina < 200:
        r = get(f"{base}/productos/vinilosimportados", params={"page": pagina})
        if r is None or r.status_code != 200:
            if pagina > 1:
                raise RuntimeError(f"Mezcalito se corto en la pagina {pagina}")
            break
        estado = _mezcalito_estado(r.text)
        prods = ((estado or {}).get("products-categories-search") or {}).get("products") or []
        nuevos = [p for p in prods if p.get("id") not in vistos]
        if not nuevos:
            break
        for p in nuevos:
            vistos.add(p.get("id"))
            if (p.get("stock") or 0) < 1 or p.get("status") != 1:
                continue
            try:
                precio = int(float(p.get("promo") or p.get("price") or 0))
                lista = int(float(p.get("price") or 0))
            except (TypeError, ValueError):
                continue
            if precio < 1000:
                continue
            partes = re.split(r"\s+[–—-]\s+", (p.get("title") or "").strip(), maxsplit=1)
            if len(partes) != 2:
                continue
            titulo, artista = partes[0].strip(), partes[1].strip()
            discos.append({"artista": artista, "titulo": titulo_lindo(titulo) if titulo.isupper() else titulo,
                           "formato": "", "precio": precio, "usado": False,
                           "etiqueta": "OFERTA" if lista and precio < lista else "", "tienda": "Mezcalito Records",
                           "link": f"{base}/producto/{p.get('hash')}", "portada": p.get("thumbnail") or ""})
        pagina += 1
        time.sleep(0.5)
    return discos

def leer_guilles():
    """Guilles: el listado carga con JavaScript, asi que leo el sitemap publico y la pagina de cada disco."""
    base = "https://www.guilles.com.ar"
    r = get(f"{base}/sitemap.xml")
    if r is None or r.status_code != 200:
        print("  Guilles: no pude leer el sitemap.")
        return []
    urls = [u for u in re.findall(r"<loc>([^<]+)</loc>", r.text) if u.count("/") >= 5 and "/lps-por-generos/" in u]
    print(f"  Guilles: {len(urls)} paginas de discos para revisar (aprox. {len(urls)//60 + 1} min).")
    discos = []
    for i, u in enumerate(urls, 1):
        rr = get(u)
        time.sleep(0.8)
        if rr is None or rr.status_code != 200:
            continue
        t = rr.text
        m = re.search(r"var s_producto = (\{[^;]*\});", t)
        try:
            info = json.loads(m.group(1)) if m else {}
        except ValueError:
            info = {}
        if not info.get("stock"):
            continue
        sopa = BeautifulSoup(t, "html.parser")
        meta = lambda prop: (sopa.find("meta", attrs={"property": prop}) or {}).get("content", "")
        nombre = BeautifulSoup(meta("og:title"), "html.parser").get_text().strip()
        try:
            precio = int(float(info.get("precio") or meta("product:price:amount") or 0))
        except (TypeError, ValueError):
            precio = 0
        if not nombre or not precio:
            continue
        artista, titulo, formato = _guilles_partir(nombre)
        discos.append({"artista": artista, "titulo": titulo, "formato": formato, "precio": precio, "usado": False,
                       "etiqueta": "OFERTA" if info.get("precio_anterior") else "", "tienda": "Guilles",
                       "link": u, "portada": meta("og:image")})
        if i % 50 == 0:
            print(f"  Guilles: {i}/{len(urls)} revisadas, {len(discos)} en stock")
    return discos

def ajustar_a_conocidos(discos, conocidos):
    """'Ac Dc' -> 'AC/DC' si otra tienda ya lo escribe asi."""
    mapa = {}
    for c in conocidos:
        if c: mapa.setdefault(_norm(c), c)
    for d in discos:
        k = _norm(d.get("artista", ""))
        if k in mapa: d["artista"] = mapa[k]
    return discos

def leer_animals():
    """Animals Records: Tiendanube. Nombres tipo 'Artista - Titulo (LP Color)'."""
    discos = leer_tiendanube("https://www.animalsrecords.com.ar/vinilos1/", "Animals Records", "https://www.animalsrecords.com.ar")
    for d in discos:
        n = d["nombre"]
        m = re.search(r'\(([^()]*)\)\s*$', n)
        if m:
            d["formato"] = m.group(1)
            n = n[:m.start()].strip()
        partes = re.split(r'\s+[–—-]\s+', n, maxsplit=1)
        if len(partes) == 2:
            d.pop("nombre")
            d["artista"], d["titulo"] = partes[0].strip(), partes[1].strip()
        else:
            d["nombre"] = n      # se separa despues con los artistas conocidos
    return discos

def leer_exiles():
    """Exiles Records: Tiendanube. Nombres tipo 'Artista – Titulo (1981) ARG VG+/EX COMENTARIO' o '... USA NUEVO'."""
    discos = leer_tiendanube("https://www.exilesrecords.com/vinilos/", "Exiles Records", "https://www.exilesrecords.com")
    out = []
    for d in discos:
        n = d.pop("nombre")
        if re.search(r'\b(CD|CASSETTE|CASETE|DVD)\b', n) and not re.search(r'\b(LP|VINYL|VINILO)\b', n, re.I):
            continue
        partes = re.split(r'\s+[–—-]\s+', n, maxsplit=1)
        artista, resto = (partes[0].strip(), partes[1].strip()) if len(partes) == 2 else ("", n)
        m = re.search(r'\s\((\d{4})\)', resto)
        if m:
            titulo, extra = resto[:m.start()].strip(), resto[m.end():].strip()
            anio = m.group(1)
        else:
            titulo, extra, anio = resto, "", ""
        nuevo = bool(re.search(r'\bNUEVO\b', extra)) and not re.search(r'COMO NUEVO', extra)
        estado = re.search(r'\b((?:M|NM|EX|VG\+?|G\+?)(?:/(?:M|NM|EX|VG\+?|G\+?))?)(?=\s|$)', extra)
        formato = []
        if anio: formato.append(anio)
        fm = re.search(r'\b(\d?LP|7"|12"|10")\b', extra)
        if fm: formato.append(fm.group(1))
        if not nuevo and estado: formato.append("estado " + estado.group(1))
        d.update({"artista": artista, "titulo": titulo, "formato": " · ".join(formato), "usado": not nuevo})
        out.append(d)
    return out

SOUNDTRACK_RE = re.compile(r"soundtrack|sound track|banda de sonido|motion picture|original score|original cast|\bost\b", re.I)
ACCESORIO_RE = re.compile(r"\b(p[uú]as?|agujas?|c[aá]psulas?|stylus|slipmat|tocadiscos|giradiscos|bandejas?|cepillo|limpiador|l[ií]quido)\b", re.I)

def ordenar_sueltos(discos):
    """Soundtracks sin artista -> 'Bandas de sonido'; accesorios afuera."""
    salida = []
    for d in discos:
        if ACCESORIO_RE.search(d.get("artista", "") + " " + d.get("titulo", "")):
            continue
        if not d.get("artista") and SOUNDTRACK_RE.search(d.get("titulo", "")):
            d["artista"] = "Bandas de sonido"
        salida.append(d)
    return salida

COLA_FORMATO = re.compile(r"""(\s*[-–,]?\s*(\(?\s*(nuevo|nueva|sellado|importado|nacional|180\s*g(r|rs|ram|ramos)?|vinyl|vinilo|viniolo|limited edition|edici[oó]n limitada|gatefold|\d+\s*[x°]?\s*lp|lp)\s*\)?))+\s*$""", re.I)
COLOR_VINYL = re.compile(r"\s*\(?\s*((limited|ltd\.?|eco|clear|transparent|translucent|colou?red|splatter|marbled?|purple|red|blue|green|yellow|white|pink|orange|gold|silver|black|grey|gray|bloodshot|emerald|neon)\s+){1,4}(vinyl|vinilo)\b[^)]*\)?\s*$", re.I)

def limpiar_titulo(d):
    """Saca de la cola del titulo 'Nuevo', 'Importado', '180g', 'Purple Vinyl', parentesis cortados, etc."""
    t, extra = d.get("titulo", ""), []
    for _ in range(3):
        antes = t
        m = COLOR_VINYL.search(t)
        if m and m.start() > 2:
            extra.insert(0, m.group(0).strip(" ()")); t = t[:m.start()].rstrip(" -,(")
        m = COLA_FORMATO.search(t)
        if m and m.start() > 2:
            extra.insert(0, m.group(0).strip(" -,()")); t = t[:m.start()].rstrip(" -,(")
        if t.count("(") > t.count(")"):                    # '(180 Gram ' cortado por la tienda
            i = t.rfind("(")
            if i > 2:
                extra.insert(0, t[i+1:].strip()); t = t[:i].rstrip(" -,")
        if t == antes: break
    t = re.sub(r"^\s*[-–]\s*", "", t).strip()
    if t and t != d.get("titulo"):
        d["titulo"] = t
        extra = re.sub(r"(?i)\b(nuevo|nueva|sellado|viniolo)\b|[()]", " ", " ".join(extra))
        extra = re.sub(r"\s+", " ", extra).strip(" -,")
        if extra and not d.get("formato"):
            d["formato"] = extra[:1].upper() + extra[1:40]
    return d

def arreglar_duos(discos, conocidos):
    """'Charly García' + '& Sting In The City' -> 'Charly García & Sting' + 'In The City' cuando el segundo artista es conocido."""
    mapa = {}
    for c in conocidos:
        if c and len(c) > 2: mapa.setdefault(_norm(c), c)
    largos = sorted(mapa, key=len, reverse=True)
    for d in discos:
        m = re.match(r"^\s*(&|/|\+|and\s|y\s)\s*(.+)$", d.get("titulo", ""), re.I)
        if not m or not d.get("artista"): continue
        resto = m.group(2)
        nr = _norm(resto)
        # 1) el duo completo ya existe en otra tienda ('Illya Kuryaki and the Valderramas')
        completo = _norm(d["artista"] + " and " + resto)
        hecho = False
        for k in largos:
            if (completo.startswith(k + " ") or _norm(d["artista"] + " " + resto).startswith(k + " ")) and len(k) > len(_norm(d["artista"])) + 2:
                n_pal = len(k.split()) - len(_norm(d["artista"]).split())
                pal = resto.split()
                # cuantas palabras del resto pertenecen al artista
                for j in range(1, len(pal)):
                    if _norm(d["artista"] + " " + " ".join(pal[:j])) in (k, k.replace(" and ", " ")) or _norm(d["artista"] + " and " + " ".join(pal[:j])) == k:
                        d["artista"] = mapa[k]; d["titulo"] = " ".join(pal[j:]); hecho = True; break
                if hecho: break
        if hecho: continue
        # 2) el segundo artista es conocido ('& Dizzy Gillespie Carter, Gillespie, Inc.')
        for k in largos:
            if nr.startswith(k + " ") and len(k) > 2:
                pal = resto.split()
                for j in range(1, len(pal)):
                    if _norm(" ".join(pal[:j])) == k:
                        d["artista"] = d["artista"] + " " + m.group(1).strip() + " " + mapa[k]
                        d["titulo"] = " ".join(pal[j:]); hecho = True; break
                if hecho: break
    return discos

def arreglar_yenny_compuestos(discos):
    """'Garcia Charly - Aznar Pedro / Garcia Charly' -> 'Charly Garcia & Pedro Aznar'"""
    for d in discos:
        a = d.get("artista", "")
        if d.get("tienda", "").startswith("Yenny") and re.search(r"\s[-/]\s", a):
            partes = []
            for p in re.split(r"\s+[-/]\s+", a):
                w = p.split()
                q = " ".join(w[1:] + w[:1]) if len(w) == 2 else p
                if q not in partes: partes.append(q)
            d["artista"] = " & ".join(partes)
    return discos

def separar_con_conocidos(discos, conocidos, solo_conocidos=False):
    """Para tiendas que ponen 'ARTISTA TITULO' todo junto: primero busca un artista conocido al principio."""
    conocidos = sorted({c.strip() for c in conocidos if c and len(c.strip()) > 1}, key=len, reverse=True)
    idx = collections.defaultdict(list)
    for c in conocidos:
        idx[c.split()[0].lower()].append((c, c))
        # muchas tiendas escriben 'DEAD WEATHER' en vez de 'The Dead Weather': lo busco tambien sin el 'The'
        m = re.match(r"(?i)the\s+(.+)", c)
        if m and len(m.group(1)) > 3:
            idx[m.group(1).split()[0].lower()].append((m.group(1), c))
    for k in idx:
        idx[k].sort(key=lambda t: len(t[0]), reverse=True)
    respaldo = armar_separador([d["nombre"] for d in discos])
    for d in discos:
        n = d.pop("nombre")
        art = tit = None
        for texto, nombre in idx.get(n.split()[0].lower() if n.split() else "", []):
            if n.lower().startswith(texto.lower() + " ") and len(n) > len(texto) + 1:
                if re.match(r"\s*(&|/|\+)", n[len(texto):]):
                    continue          # 'Charly Garcia & Sting ...': el artista sigue, no cortar aca
                art = nombre if nombre.lower() != texto.lower() else n[:len(texto)]
                tit = n[len(texto):].strip(); break
        if art:
            pass
        elif solo_conocidos:
            art, tit = "", n
        else:
            art, tit = respaldo(n)
        d["artista"], d["titulo"] = titulo_lindo(art), titulo_lindo(tit)
    return discos

# ---------- 3. Portadas (MusicBrainz + Cover Art Archive) ----------
def limpiar_para_buscar(t):
    t = re.sub(r'\(.*?\)', '', t)
    t = t.split(':')[0]
    t = re.sub(r'\b\d+°?\s*(Anniversary|Aniversario)\b.*', '', t, flags=re.I)
    t = re.sub(r'\b(RSD|BF|Box Set|Deluxe|Remaster(ed)?|Edition)\b.*', '', t, flags=re.I)
    return re.sub(r'["\\]', '', t).strip()

MEMORIA2 = CARPETA / "portadas_v2.json"   # portada original (grande) por disco

def agrandar(url):
    """Pide la foto de la tienda en mejor resolucion cuando se puede."""
    if not url: return ""
    if "mitiendanube.com" in url or "/stores/" in url:
        url = re.sub(r'-(\d+)-(\d+)\.(webp|jpg|jpeg|png)', r'-1024-1024.\3', url)
    url = re.sub(r'-\d{2,4}x\d{2,4}(\.(?:jpe?g|png|webp))', r'\1', url)   # WordPress: sacar -300x300
    if "?resize=" in url: url = url.split("?")[0]
    url = url.replace("/front-250", "/front-500")
    return url

def _norm(t):
    t = unicodedata.normalize("NFD", t.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r'^the\s+', '', t)
    return re.sub(r'[^a-z0-9]+', ' ', t).strip()

def _parecido(a, b):
    a, b = _norm(a), _norm(b)
    if not a or not b: return 0
    if a == b or a in b or b in a: return 1
    return difflib.SequenceMatcher(None, a, b).ratio()

def buscar_deezer(artista, titulo):
    """Deezer: rapido y con tapas de 1000 px. Devuelve url, "" si no hay, None si fallo la conexion."""
    q_tit = limpiar_para_buscar(titulo)
    if not q_tit or not artista: return ""
    for q in (f'artist:"{artista}" album:"{q_tit}"', f'{artista} {q_tit}'):
        try:
            r = requests.get("https://api.deezer.com/search/album", params={"q": q, "limit": 10}, headers=UA, timeout=20)
            j = r.json()
            if r.status_code != 200 or "error" in j:
                return None           # nos limitaron: no es que no haya portada, probamos manana
            datos = j.get("data", [])
        except (requests.RequestException, ValueError):
            return None
        time.sleep(0.15)
        mejor, puntos = "", 0
        for x in datos:
            pa = _parecido(artista, x.get("artist", {}).get("name", ""))
            pt = _parecido(q_tit, x.get("title", ""))
            if pa >= 0.8 and pt >= 0.7 and pa + pt > puntos and x.get("cover_xl"):
                mejor, puntos = x["cover_xl"], pa + pt
        if mejor: return mejor
    return ""

def buscar_portada(artista, titulo, ultima):
    """MusicBrainz + Cover Art Archive (para lo que no esta en Deezer)."""
    q_art = re.sub(r'["\\()]', '', artista)
    q_tit = limpiar_para_buscar(titulo)
    if not q_tit:
        return ""
    espera = 1.1 - (time.time() - ultima[0])          # MusicBrainz pide 1 consulta por segundo
    if espera > 0:
        time.sleep(espera)
    ultima[0] = time.time()
    try:
        r = requests.get("https://musicbrainz.org/ws/2/release-group/",
                         params={"query": f'artist:"{q_art}" AND releasegroup:"{q_tit}"', "fmt": "json", "limit": 3},
                         headers=UA, timeout=30)
        if r.status_code == 503:
            time.sleep(3)
            return None
        grupos = r.json().get("release-groups", [])
    except (requests.RequestException, ValueError):
        return None
    for g in grupos:
        if int(g.get("score", 0)) < 85:
            continue
        url = f"https://coverartarchive.org/release-group/{g['id']}/front-500"
        try:
            h = requests.head(url, headers=UA, timeout=20, allow_redirects=True)
            if h.ok:
                return url
        except requests.RequestException:
            pass
    return ""

def _clave(d):
    return (d["artista"] + " || " + d["titulo"]).lower()

def cargar_memoria():
    if MEMORIA2.exists():
        return json.loads(MEMORIA2.read_text(encoding="utf-8"))
    # primera vez: aprovecho lo que ya se habia encontrado, en tamaño grande
    vieja = json.loads(MEMORIA.read_text(encoding="utf-8")) if MEMORIA.exists() else {}
    return {k: v.replace("/front-250", "/front-500") for k, v in vieja.items() if v}

def completar_portadas(discos, memoria):
    for d in discos:
        d["portada"] = agrandar(d.get("portada", ""))
        d["alt"] = memoria.get(_clave(d), "")
        if not d["portada"]:
            d["portada"], d["alt"] = d["alt"], ""
        if d["alt"] == d["portada"]:
            d["alt"] = ""

def poner_portadas(discos, limite, minutos=0):
    """Busca la portada original de TODOS los discos (sirve de respaldo si la foto de la tienda falla o se ve chica)."""
    memoria = cargar_memoria()
    claves, ejemplo = [], {}
    for d in discos:
        k = _clave(d)
        if d["artista"] and k not in memoria and k not in ejemplo:
            claves.append(k); ejemplo[k] = d
    if limite:
        claves = claves[:limite]
    print(f"Portadas: {len(memoria)} ya conocidas, voy a buscar {len(claves)} (puede tardar unas horas; se puede cortar con Ctrl+C y sigue donde quedo).")
    ultima = [0.0]
    try:
        hasta = time.time() + minutos * 60 if minutos else None
        sin_respuesta = 0      # busquedas seguidas sin resultado (si son muchas, nos estan limitando)
        for i, k in enumerate(claves, 1):
            if hasta and time.time() > hasta:
                print(f"  Llegue al tope de {minutos} minutos: sigo manana con las que faltan.")
                break
            if sin_respuesta >= 40:
                print("  Los servicios de portadas dejaron de responder: sigo manana con las que faltan.")
                break
            d = ejemplo[k]
            res = buscar_deezer(d["artista"], d["titulo"])
            if not res:
                res2 = buscar_portada(d["artista"], d["titulo"], ultima)
                res = res2 if res2 else (None if res is None or res2 is None else "")
            if res is not None:
                memoria[k] = res
            sin_respuesta = sin_respuesta + 1 if res is None else 0
            if i % 50 == 0 or i == len(claves):
                MEMORIA2.write_text(json.dumps(memoria, ensure_ascii=False), encoding="utf-8")
                encontradas = sum(1 for kk in claves[:i] if memoria.get(kk))
                print(f"  {i}/{len(claves)} buscadas, {encontradas} con portada")
    except KeyboardInterrupt:
        print("  Cortado. Guardo lo encontrado y armo la pagina igual.")
    MEMORIA2.write_text(json.dumps(memoria, ensure_ascii=False), encoding="utf-8")
    completar_portadas(discos, memoria)


# ---------- 4. Armar la pagina ----------
def armar_html(discos):
    plantilla = (CARPETA / "plantilla.html").read_text(encoding="utf-8")
    datos = json.dumps(discos, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = plantilla.replace("/*__DATOS__*/[]", datos).replace("__FECHA__", time.strftime("%d/%m/%Y"))
    SALIDA_HTML.write_text(html, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limite", type=int, default=0, help="buscar portadas solo para N discos (para probar)")
    ap.add_argument("--sin-portadas", action="store_true", help="no buscar portadas nuevas (usa las ya encontradas)")
    ap.add_argument("--minutos-portadas", type=int, default=0, help="tope de minutos para buscar portadas (0 = sin tope)")
    ap.add_argument("--tiendas", default="insomnio,vader,exit,maniac,animals,exiles,msml,yenny,lef,guilles,jarana,abraxas,cueva,discosdeoro,plaza,mezcalito", help="cuales volver a leer (las demas se toman de la corrida anterior)")
    a = ap.parse_args()
    quiero = {t.strip().lower() for t in a.tiendas.split(",")}
    resumen = []
    NOMBRES_TIENDA = {"insomnio": "Insomnio Discos", "vader": "Vader Records", "exit": "Exit Music Records", "maniac": "Maniac Records", "guilles": "Guilles", "animals": "Animals Records", "exiles": "Exiles Records", "msml": "Muzik Saved My Life", "yenny": "Yenny / El Ateneo", "lef": "LEF Casa de Música", "jarana": "Jarana Records", "abraxas": "Abraxas Discos", "cueva": "La Cueva Musical", "discosdeoro": "Discos de Oro", "plaza": "Plaza Música", "mezcalito": "Mezcalito Records"}
    anteriores = json.loads(SALIDA_JSON.read_text(encoding="utf-8")) if SALIDA_JSON.exists() else []

    def tienda(nombre, funcion):
        if nombre not in quiero:
            # no la volvemos a leer: usamos los discos de la corrida anterior
            res = [d for d in anteriores if d.get("tienda") == NOMBRES_TIENDA[nombre]]
            resumen.append(f"{nombre}: {len(res)} (anterior)")
            return res
        print(f"Leyendo {nombre}...")
        res = []
        for intento in (1, 2):
            try:
                res = funcion()
            except Exception as e:
                print(f"  {nombre}: fallo ({type(e).__name__}: {e}).")
                res = []
            viejos = [d for d in anteriores if d.get("tienda") == NOMBRES_TIENDA[nombre]]
            # una tienda no pierde la mitad del catalogo de un dia para el otro: si pasa, es que se corto la lectura
            raro = len(viejos) >= 100 and len(res) < len(viejos) * 0.6
            if (res and not raro) or intento == 2:
                break
            if res:
                print(f"  {nombre}: trajo {len(res)} y ayer eran {len(viejos)}, pruebo de nuevo en un minuto...")
            else:
                print(f"  {nombre}: no trajo nada, pruebo de nuevo en un minuto...")
            time.sleep(60)
        if res and len(viejos) >= 100 and len(res) < len(viejos) * 0.6:
            print(f"  {nombre}: sigue trayendo {len(res)} contra {len(viejos)} de ayer, dejo lo de ayer.")
            resumen.append(f"{nombre}: {len(res)} -> {len(viejos)} (anterior, lectura cortada)")
            return viejos
        if not res:
            if viejos:
                # si una tienda falla un dia (se cayo, nos bloqueo), no la vaciamos: dejamos lo de ayer
                print(f"  {nombre}: no trajo nada, dejo los {len(viejos)} discos de la corrida anterior.")
                resumen.append(f"{nombre}: 0 -> {len(viejos)} (anterior, fallo hoy)")
                return viejos
        resumen.append(f"{nombre}: {len(res)}")
        return res

    ins = tienda("insomnio", lambda: leer_insomnio(bajar_insomnio()))
    vad = tienda("vader", leer_vader)
    exi = tienda("exit", leer_exit)
    man = tienda("maniac", leer_maniac)
    gui = tienda("guilles", leer_guilles)
    ani = tienda("animals", leer_animals)
    exl = tienda("exiles", leer_exiles)
    msm = tienda("msml", leer_msml)
    yen = tienda("yenny", leer_yenny)
    lef = tienda("lef", leer_lef)
    jar = tienda("jarana", leer_jarana)
    abr = tienda("abraxas", leer_abraxas)
    cue = tienda("cueva", leer_cueva)
    oro = tienda("discosdeoro", leer_discosdeoro)
    pla = tienda("plaza", leer_plaza)
    mez = tienda("mezcalito", leer_mezcalito)
    conocidos = [d["artista"] for d in ins + vad + exi + gui + ani + exl + msm + jar if d.get("artista")]
    if man and "nombre" in man[0]:
        man = separar_con_conocidos(man, conocidos)
    for d in exi:
        if "nombre" in d and SOUNDTRACK_RE.search(d["nombre"]):
            d["artista"], d["titulo"] = "Bandas de sonido", d.pop("nombre")
    sueltos = [d for d in ani + lef + exi if "nombre" in d]
    if sueltos:
        separar_con_conocidos(sueltos, conocidos + [d["artista"] for d in man])
    if lef:
        corregir_invertidos(lef, conocidos + [d["artista"] for d in man])
    sueltos_abr = [d for d in abr if "nombre" in d]
    if sueltos_abr:
        separar_por_final(sueltos_abr, conocidos + [d["artista"] for d in man + lef + yen if d.get("artista")])
    abr[:] = [d for d in abr if d.get("artista")]
    sueltos_cue = [d for d in cue if "nombre" in d]
    if sueltos_cue:
        candidatos = [c for c in conocidos + [d["artista"] for d in man + lef + yen + abr if d.get("artista")]
                      if c and len(c.strip()) > 3 and _norm(c) not in PALABRAS_SUELTAS]
        separar_con_conocidos(sueltos_cue, candidatos, solo_conocidos=True)
    cue[:] = [d for d in cue if d.get("artista") and d.get("titulo") and _norm(d["artista"]) not in PALABRAS_SUELTAS]
    sueltos_pla = [d for d in pla if "nombre" in d]
    if sueltos_pla:
        separar_con_conocidos(sueltos_pla, candidatos if sueltos_cue else conocidos, solo_conocidos=True)
    pla[:] = [d for d in pla if d.get("artista") and d.get("titulo") and _norm(d["artista"]) not in PALABRAS_SUELTAS]
    for d in cue:
        d["artista"], d["titulo"] = titulo_lindo(d["artista"]), titulo_lindo(d["titulo"])
    if gui:
        ajustar_a_conocidos(gui, [d["artista"] for d in ins + vad + exi + man + ani + exl + msm])
    if yen and any(d["artista"] for d in yen):
        dar_vuelta_apellidos(yen, conocidos + [d["artista"] for d in man])
    discos = ins + vad + exi + man + gui + ani + exl + msm + yen + lef + jar + abr + cue + oro + pla + mez
    for d in discos:
        d.pop("autor", None); d.pop("oferta", None)
    # los que siguen sin artista (por ej. de corridas anteriores): solo si empiezan con un artista conocido
    faltan = [d for d in discos if not d.get("artista") and d.get("titulo")]
    if faltan:
        for d in faltan:
            d["nombre"] = d["titulo"]
        separar_con_conocidos(faltan, [d["artista"] for d in discos if d.get("artista")], solo_conocidos=True)
    discos = arreglar_yenny_compuestos(discos)
    arreglar_duos(discos, [d["artista"] for d in discos if d.get("artista")])
    for d in discos:
        limpiar_titulo(d)
    discos = ordenar_sueltos(discos)
    print("Vinilos por tienda -> " + " | ".join(resumen) + f" | TOTAL: {len(discos)}")
    if a.sin_portadas:
        completar_portadas(discos, cargar_memoria())
    else:
        poner_portadas(discos, a.limite, a.minutos_portadas)
    discos.sort(key=lambda d: unicodedata.normalize("NFD", re.sub(r"^the ", "", d["artista"], flags=re.I).lower()))
    # un disco por renglon: asi GitHub guarda solo lo que cambia cada dia
    SALIDA_JSON.write_text("[\n" + ",\n".join(json.dumps(d, ensure_ascii=False, separators=(",", ":")) for d in discos) + "\n]\n", encoding="utf-8")
    armar_html(discos)
    con = sum(1 for d in discos if d["portada"])
    print(f"Listo: {len(discos)} vinilos, {con} con portada. Abri {SALIDA_HTML.name} (doble clic) para ver la pagina.")

if __name__ == "__main__":
    main()
