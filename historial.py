# -*- coding: utf-8 -*-
"""
Historial de precios de MundoVinilo.

Cada dia compara los discos de hoy (datos.json) con los de la vez anterior y anota en
historial/eventos.csv solo lo que cambio:

  alta    el disco aparecio en la tienda
  precio  cambio el precio
  baja    el disco ya no esta (se vendio o lo sacaron)

Asi el archivo crece poco y despues se puede reconstruir el precio de cualquier disco
en cualquier dia. historial/ultimo.json guarda la foto del dia para comparar manana.

Uso:  python historial.py
"""
import csv, json, time
from pathlib import Path

CARPETA = Path(__file__).parent
HIST = CARPETA / "historial"
EVENTOS = HIST / "eventos.csv"
ULTIMO = HIST / "ultimo.json"
COLUMNAS = ["fecha", "evento", "tienda", "artista", "titulo", "usado", "precio", "precio_anterior", "link"]


def main():
    HIST.mkdir(exist_ok=True)
    hoy = time.strftime("%Y-%m-%d")
    discos = json.loads((CARPETA / "datos.json").read_text(encoding="utf-8"))
    actual = {}
    for d in discos:
        if d.get("link") and d.get("precio"):
            # Insomnio no tiene pagina por disco: su link es la planilla, asi que uso artista+titulo
            clave = d["link"] if "docs.google" not in d["link"] else f'insomnio|{d["artista"]}|{d["titulo"]}|{d.get("formato","")}'
            actual[clave] = {"tienda": d["tienda"], "artista": d.get("artista", ""), "titulo": d.get("titulo", ""),
                             "usado": 1 if d.get("usado") else 0, "precio": int(d["precio"]), "link": d["link"]}
    anterior = json.loads(ULTIMO.read_text(encoding="utf-8")) if ULTIMO.exists() else {}

    filas = []
    for k, d in actual.items():
        a = anterior.get(k)
        if a is None:
            filas.append([hoy, "alta", d["tienda"], d["artista"], d["titulo"], d["usado"], d["precio"], "", d["link"]])
        elif a["precio"] != d["precio"]:
            filas.append([hoy, "precio", d["tienda"], d["artista"], d["titulo"], d["usado"], d["precio"], a["precio"], d["link"]])
    # una tienda que hoy fallo vuelve con los discos de ayer (ver actualizar.py), asi que no genera bajas falsas
    for k, a in anterior.items():
        if k not in actual:
            filas.append([hoy, "baja", a["tienda"], a["artista"], a["titulo"], a["usado"], "", a["precio"], a["link"]])

    nuevo = not EVENTOS.exists()
    with EVENTOS.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if nuevo:
            w.writerow(COLUMNAS)
        w.writerows(filas)
    # un disco por renglon: GitHub guarda solo lo que cambia
    ULTIMO.write_text("{\n" + ",\n".join(json.dumps(k, ensure_ascii=False) + ":" + json.dumps(v, ensure_ascii=False, separators=(",", ":"))
                                         for k, v in sorted(actual.items())) + "\n}\n", encoding="utf-8")
    cuenta = {e: sum(1 for x in filas if x[1] == e) for e in ("alta", "precio", "baja")}
    print(f"Historial {hoy}: {cuenta['alta']} altas, {cuenta['precio']} cambios de precio, {cuenta['baja']} bajas.")


if __name__ == "__main__":
    main()
