#!/usr/bin/env python3
"""Genera un addon estático de Stremio con películas ordenadas por nota media.

Dos pasos, separados porque el primero es lento (~50 min) y el segundo no (~3 min):

  generar.py --recorrer   Recorre el "top" de FilmAffinity (películas, sin documentales,
                          series ni telefilms, mínimo 1.000 votos), se queda con las de
                          nota >= NOTA_MIN, las pasa a ID de IMDb (Wikidata y, si falta,
                          buscador de IMDb) y lo guarda en datos/catalogo.json (va en git).
  generar.py              Con datos/catalogo.json, descarga las fichas de Cinemeta y
                          escribe el addon en docs/ para GitHub Pages.

--reusar (con --recorrer) retoma un recorrido cortado desde la última fase guardada.
"""
import json
import re
import shutil
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

from curl_cffi import requests

NOTA_MIN = 6.0
PAGINA_STREMIO = 100          # elementos por página de catálogo
PAUSA = 3.0                   # segundos entre peticiones a la web (a 1 s salta el límite tras ~1.000)
RAIZ = Path(__file__).resolve().parent
SALIDA = RAIZ / "docs"
PAGINA = RAIZ / "pagina"                            # web de instalación (botón "Fix Score")
WEB = "https://tlmak0.github.io/stremio-score/"
CACHE_IMDB = RAIZ / "datos" / "imdb-extra.json"     # emparejamientos fuera de Wikidata
CATALOGO = RAIZ / "datos" / "catalogo.json"         # resultado del recorrido (va en git)
LISTADO = RAIZ / "datos" / ".listado.json"          # recorrido en bruto, para --reusar

CINEMETA = "https://v3-cinemeta.strem.io/meta/movie/{}.json"
BASE = "https://www.filmaffinity.com/es/topgen.php"
FILTRO = (f"movietype=movie%7Cex-tv&country=&fromyear=1874&toyear={time.localtime().tm_year}"
          "&ratingcount=3&runtimemin=0&runtimemax=7&orderby=avg")

GENEROS = {  # código web -> nombre en Stremio (sin Documental ni Serie de TV)
    "AC": "Acción", "AN": "Animación", "AV": "Aventuras", "BE": "Bélico",
    "C-F": "Ciencia ficción", "F-N": "Cine negro", "CO": "Comedia", "DR": "Drama",
    "FAN": "Fantástico", "INF": "Infantil", "INT": "Intriga", "MU": "Musical",
    "RO": "Romance", "TE": "Terror", "TH": "Thriller", "WE": "Western",
}


def epocas(anio_actual):
    """Tramos de años, de más reciente a más antiguo: (id, nombre, desde, hasta).

    De 5 en 5 años desde 1990; antes, décadas; y todo lo anterior a 1960 junto.
    Cada tramo es un catálogo propio, para que salga como fila en la portada de Stremio.
    """
    tramos = []
    desde = anio_actual // 5 * 5
    while desde >= 1990:
        hasta = desde + 4
        nombre = str(desde) if desde == anio_actual else f"{desde}–{min(hasta, anio_actual)}"
        tramos.append((f"score-{desde}", nombre, desde, hasta))
        desde -= 5
    for decada in (1980, 1970, 1960):
        tramos.append((f"score-{decada}", f"Años {decada % 100}", decada, decada + 9))
    tramos.append(("score-antes-1960", "Antes de 1960", 0, 1959))
    return tramos


web = requests.Session(impersonate="chrome")


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def pedir(metodo, url, **kw):
    espera = 60
    for intento in range(12):
        try:
            r = web.request(metodo, url, timeout=30, **kw)
            if r.status_code == 200:
                return r.text
            if r.status_code == 429:      # límite de peticiones: esperar de verdad
                # El Retry-After de la web (~60-90 s) se queda corto: el límite es por
                # número de peticiones, así que la espera propia sigue creciendo igual.
                ra = r.headers.get("Retry-After", "")
                pausa = max(int(ra), espera) if ra.isdigit() else espera
                log(f"  429: espero {pausa} s (intento {intento + 1})")
                time.sleep(pausa)
                espera = min(espera * 2, 600)
                continue
            log(f"  {r.status_code} en {url} (intento {intento + 1})")
        except Exception as e:  # red
            log(f"  error {e} (intento {intento + 1})")
        time.sleep(5 * (intento + 1))
    raise SystemExit(f"No se pudo descargar {url}")


def parsear(html):
    pelis = []
    for blk in html.split('data-movie-id="')[1:]:
        fid = blk[: blk.index('"')]
        t = re.search(r'mc-title">\s*<a[^>]*>([^<]+)', blk)
        y = re.search(r'mc-year[^>]*>(\d{4})', blk)
        a = re.search(r'class="avg[^"]*">([\d,]+)', blk)
        c = re.search(r'class="count[^"]*">([\d.]+)', blk)
        if not (t and a and c):
            raise SystemExit(f"Formato inesperado en la película {fid}: ¿ha cambiado la web?")
        pelis.append({
            "fa": fid, "titulo": t.group(1).strip(), "anio": y and int(y.group(1)),
            "nota": float(a.group(1).replace(",", ".")), "votos": int(c.group(1).replace(".", "")),
        })
    return pelis


def recorrer(genero=None, hasta_nota=None):
    """Recorre un listado del top. Si hasta_nota es None, lo recorre entero."""
    url = f"{BASE}?{FILTRO}" + (f"&genres=%2B{genero}" if genero else "")
    html = pedir("GET", url)
    filtro = re.search(r'"filter":(\{.*?\}),"lastFilter"', html).group(1)
    total = int(re.search(r'"tmResCount":(\d+)', html).group(1))
    tam = int(re.search(r'"tmPageSize":(\d+)', html).group(1))
    pelis = parsear(html)
    desde = tam
    while desde < total and not (hasta_nota and pelis[-1]["nota"] < hasta_nota):
        time.sleep(PAUSA)
        html = pedir("POST", url, data={"from": desde, "paramGrid": filtro, "orderby": "avg", "showHeader": 1},
                     headers={"X-Requested-With": "XMLHttpRequest", "Referer": url})
        nuevas = parsear(html)
        if not nuevas:
            break
        pelis += nuevas
        desde += tam
    return pelis, total


def unicas(pelis):
    vistas, out = set(), []
    for p in pelis:
        if p["fa"] not in vistas:
            vistas.add(p["fa"])
            out.append(p)
    return out


# ---------- IMDb ----------

def mapa_wikidata():
    q = "SELECT ?fa ?imdb WHERE { ?f wdt:P480 ?fa . ?f wdt:P345 ?imdb . }"
    r = requests.get("https://query.wikidata.org/sparql", params={"query": q, "format": "json"},
                     headers={"User-Agent": "stremio-score/1.0"}, timeout=180)
    r.raise_for_status()
    mapa = {}
    for b in r.json()["results"]["bindings"]:
        imdb = b["imdb"]["value"]
        if imdb.startswith("tt"):
            mapa.setdefault(b["fa"]["value"], imdb)
    return mapa


def normal(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def buscar_imdb(titulo, anio):
    if not titulo:
        return None
    t = normal(titulo)
    r = requests.get(f"https://v3.sg.media-imdb.com/suggestion/x/{quote(t)}.json", timeout=30)
    if r.status_code != 200:
        return None
    cands = [d for d in r.json().get("d", []) if d.get("id", "").startswith("tt")
             and d.get("qid") in ("movie", "tvMovie", "video") and d.get("y")
             and anio and abs(d["y"] - anio) <= 1]
    exactos = [d for d in cands if normal(d.get("l", "")) == t]
    elegido = (exactos or cands or [None])[0]
    return elegido and elegido["id"]


def titulo_original(fid):
    html = pedir("GET", f"https://www.filmaffinity.com/es/film{fid}.html")
    m = re.search(r"T[íi]tulo original</dt>\s*<dd[^>]*>\s*([^<]+)", html)
    return m and re.sub(r"\s*\(.*?\)\s*$", "", m.group(1).strip())


def emparejar(pelis):
    log("Wikidata…")
    wd = mapa_wikidata()
    extra = json.loads(CACHE_IMDB.read_text()) if CACHE_IMDB.exists() else {}
    faltan = []
    for p in pelis:
        p["imdb"] = wd.get(p["fa"]) or extra.get(p["fa"])
        if not p["imdb"] and p["fa"] not in extra:
            faltan.append(p)
    log(f"  Wikidata: {sum(1 for p in pelis if p['fa'] in wd)}/{len(pelis)}; a buscar en IMDb: {len(faltan)}")
    for i, p in enumerate(faltan, 1):
        time.sleep(PAUSA)
        orig = titulo_original(p["fa"])
        p["original"] = orig
        p["imdb"] = buscar_imdb(orig, p["anio"]) or buscar_imdb(p["titulo"], p["anio"])
        extra[p["fa"]] = p["imdb"]          # None también se guarda: no reintentar cada vez
        guardar_cache(extra)                # tras cada una: si se corta, no se pierde nada
        if i % 25 == 0:
            log(f"  {i}/{len(faltan)}")
    guardar_cache(extra)


def guardar_cache(extra):
    CACHE_IMDB.parent.mkdir(exist_ok=True)
    CACHE_IMDB.write_text(json.dumps(dict(sorted(extra.items())), indent=1, ensure_ascii=False))


# ---------- Stremio ----------

def meta(p):
    nota = f"{p['nota']:.1f}".replace(".", ",")
    votos = f"{p['votos']:,}".replace(",", ".")
    return {
        "id": p["imdb"], "type": "movie", "name": p["titulo"],
        "poster": f"https://images.metahub.space/poster/medium/{p['imdb']}/img",
        "releaseInfo": str(p["anio"] or ""),
        "description": f"★ {nota} · {votos} votos",
    }


def ficha_cinemeta(imdb):
    """Ficha completa de Cinemeta, o None si no la da (entonces Stremio usará la de Cinemeta)."""
    for intento in range(3):
        try:
            r = requests.get(CINEMETA.format(imdb), timeout=30)
            if r.status_code == 200:
                return r.json().get("meta") or None
            if r.status_code == 404:
                return None
        except Exception:
            pass
        time.sleep(5 * (intento + 1))
    return None


def fichas(pelis):
    """Ficha de cada película: la de Cinemeta más la nota de FilmAffinity.

    Stremio no mezcla fichas de varios addons: usa la del primero de la lista que
    responda. Si este addon va antes que Cinemeta, su ficha tiene que ir completa.
    """
    log("Fichas de Cinemeta…")
    with ThreadPoolExecutor(4) as hilos:
        cinemeta = list(hilos.map(ficha_cinemeta, [p["imdb"] for p in pelis]))
    out = {}
    for p, m in zip(pelis, cinemeta):
        if not m:
            continue
        nota = f"{p['nota']:.1f}".replace(".", ",")
        votos = f"{p['votos']:,}".replace(",", ".")
        m = {k: v for k, v in m.items() if k not in ("popularities", "popularity")}
        m["id"] = p["imdb"]
        m["name"] = p["titulo"]           # título en español, como en el catálogo
        linea = f"★ FilmAffinity {nota} ({votos} votos)"
        m["description"] = linea + ("\n\n" + m["description"] if m.get("description") else "")
        enlace = {"name": nota, "category": "FilmAffinity",
                  "url": f"https://www.filmaffinity.com/es/film{p['fa']}.html"}
        links = m.get("links") or []
        pos = next((i + 1 for i, link in enumerate(links) if link.get("category") == "imdb"), 0)
        m["links"] = links[:pos] + [enlace] + links[pos:]
        out[p["imdb"]] = m
    log(f"  {len(out)}/{len(pelis)} (las que faltan, sin ficha propia: sale la de Cinemeta)")
    return out


def escribir_catalogo(carpeta, pelis, genero=None):
    """Escribe un catálogo paginado en carpeta (= catalog/movie/<id>/)."""
    metas = [meta(p) for p in pelis]
    paginas = [metas[i:i + PAGINA_STREMIO] for i in range(0, len(metas), PAGINA_STREMIO)] or [[]]
    for n, trozo in enumerate(paginas):
        skip = n * PAGINA_STREMIO
        nombres = []
        if genero is None:
            nombres.append("" if skip == 0 else f"skip={skip}")
        else:
            nombres.append(f"genre={genero}" + (f"&skip={skip}" if skip else ""))
            if skip:
                nombres.append(f"skip={skip}&genre={genero}")
        for nombre in nombres:
            f = carpeta / f"{nombre}.json" if nombre else carpeta.with_suffix(".json")
            f.write_text(json.dumps({"metas": trozo}, ensure_ascii=False, separators=(",", ":")))


def recorrer_todo(reusar):
    """Recorre listado y géneros guardando cada fase; con reusar, salta las ya hechas."""
    d = json.loads(LISTADO.read_text()) if reusar and LISTADO.exists() else {}
    guardar = lambda: (LISTADO.parent.mkdir(exist_ok=True),
                       LISTADO.write_text(json.dumps(d, ensure_ascii=False)))
    if "pelis" in d:
        log(f"Listado completo: reutilizo {len(d['pelis'])} de {LISTADO.name}")
    else:
        log("Listado completo (para verificar que no falta nada)…")
        todas, total = recorrer()
        unic = unicas(todas)
        log(f"  {len(unic)} únicas de {total} anunciadas ({len(todas)} filas)")
        if len(unic) != total:
            raise SystemExit("La paginación ha perdido o repetido películas; no publico nada.")
        pelis = [p for p in unic if p["nota"] >= NOTA_MIN]
        pelis.sort(key=lambda p: (-p["nota"], -p["votos"]))
        log(f"  con nota >= {NOTA_MIN}: {len(pelis)}")
        d = {"pelis": pelis, "generos": {}}
        guardar()

    for cod, nombre in GENEROS.items():
        if nombre in d["generos"]:
            continue
        time.sleep(PAUSA)
        g, _ = recorrer(cod, hasta_nota=NOTA_MIN)
        d["generos"][nombre] = sorted(p["fa"] for p in g if p["nota"] >= NOTA_MIN)
        guardar()
        log(f"  {nombre}: {len(d['generos'][nombre])}")
    return d["pelis"], d["generos"]


def recorrer_y_guardar(reusar):
    """Paso lento: FilmAffinity + IMDb -> datos/catalogo.json."""
    pelis, por_genero = recorrer_todo(reusar)
    emparejar(pelis)
    sin = [p for p in pelis if not p["imdb"]]
    log(f"Sin ID de IMDb: {len(sin)} (se omiten)")
    for p in sin:
        log(f"  - {p['titulo']} ({p['anio']}) film{p['fa']}")
    for p in pelis:
        p.pop("original", None)
        p["generos"] = [g for g, ids in por_genero.items() if p["fa"] in ids]
    CATALOGO.parent.mkdir(exist_ok=True)
    # una película por línea: el diff semanal en git se lee película a película
    CATALOGO.write_text("[\n" + ",\n".join(json.dumps(p, ensure_ascii=False) for p in pelis) + "\n]\n")
    log(f"Guardado {CATALOGO.relative_to(RAIZ)}: {len(pelis)} películas")


def publicar():
    """Paso rápido: datos/catalogo.json -> docs/."""
    pelis = json.loads(CATALOGO.read_text())
    por_genero = {g: set() for g in GENEROS.values()}
    vistos, ok = set(), []                 # no repetir el mismo tt en el catálogo
    for p in pelis:
        for g in p.get("generos", []):
            por_genero.setdefault(g, set()).add(p["fa"])
        if p["imdb"] and p["imdb"] not in vistos:
            vistos.add(p["imdb"])
            ok.append(p)
    escribir_addon(ok, por_genero, fichas(ok))


def main():
    if "--recorrer" in sys.argv:
        recorrer_y_guardar("--reusar" in sys.argv)
    else:
        publicar()


def escribir_addon(ok, por_genero, metas, anio_actual=None):
    """Escribe docs/: manifest, catálogos (general y por época, con filtro de género) y fichas."""
    anio_actual = anio_actual or time.localtime().tm_year
    if SALIDA.exists():
        shutil.rmtree(SALIDA)
    extra = [{"name": "genre", "options": list(GENEROS.values())}, {"name": "skip"}]
    catalogos = [("score", "Mejor valoradas", ok)]
    for cid, nombre, desde, hasta in epocas(anio_actual):
        catalogos.append((cid, f"Mejor valoradas · {nombre}",
                          [p for p in ok if p["anio"] and desde <= p["anio"] <= hasta]))

    for cid, _, pelis in catalogos:
        carpeta = SALIDA / "catalog" / "movie" / cid
        carpeta.mkdir(parents=True)
        escribir_catalogo(carpeta, pelis)
        for nombre, ids in por_genero.items():
            escribir_catalogo(carpeta, [p for p in pelis if p["fa"] in ids], nombre)
        log(f"  {cid}: {len(pelis)}")

    carpeta = SALIDA / "meta" / "movie"
    carpeta.mkdir(parents=True)
    for imdb, m in metas.items():
        (carpeta / f"{imdb}.json").write_text(json.dumps({"meta": m}, ensure_ascii=False, separators=(",", ":")))

    manifest = {
        "id": "org.tlmak0.score",
        "version": "1.2.0",
        "name": "Score",
        "description": f"Películas con nota media ≥ {NOTA_MIN:g} y más de 1.000 votos, de mejor a peor "
                       f"({len(ok)} títulos), también por época. Sin documentales, series ni telefilms. "
                       f"Para ver la nota de FilmAffinity en la ficha, pulsa «Fix Score» en {WEB}",
        "resources": ["catalog", "meta"],
        "types": ["movie"],
        "idPrefixes": ["tt"],
        "catalogs": [{"type": "movie", "id": cid, "name": nombre, "extra": extra}
                     for cid, nombre, _ in catalogos],
        "behaviorHints": {"configurable": False},
    }
    (SALIDA / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False))
    (SALIDA / ".nojekyll").write_text("")
    for f in PAGINA.iterdir():
        shutil.copy(f, SALIDA / f.name)
    log(f"Listo: {len(ok)} películas en {SALIDA}")

if __name__ == "__main__":
    main()
