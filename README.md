# stremio-score

Addon de Stremio con un catálogo **"Mejor valoradas"**: películas ordenadas por nota
media de mejor a peor, con filtro por género.

Además, un catálogo por época (cada uno es una fila en la portada de Stremio y también
tiene filtro por género): de 5 en 5 años desde 1990 (2025–2026, 2020–2024… 1990–1994),
años 80, 70 y 60, y "Antes de 1960".

- Nota media **≥ 6,0** y **más de 1.000 votos**.
- Solo películas: sin documentales, series ni telefilms.
- Da también la ficha de cada película del catálogo: la de Cinemeta, con el título en
  español y la nota de FilmAffinity al principio de la sinopsis ("🍿 9,0 · 179.208
  votos"). Los enlaces para verla salen de los addons que tengas instalados.

## Instalar

Entra en **https://tlmak0.github.io/stremio-score/**, pulsa **Fix Score** y aprueba el
acceso en la web de Stremio que se abre (o con el enlace/QR desde otro aparato). Sin
contraseña: es el mismo enlace de aparatos (`link.stremio.com`) con el que inician sesión
las apps de tele de Stremio. Eso instala el addon (o lo actualiza) y lo coloca antes
que Cinemeta en tu lista de addons. Va a la cuenta, así que aparece en todos los aparatos
con esa cuenta (también en la tele: ciérrala y ábrela).

Por qué antes que Cinemeta: Stremio no mezcla fichas, usa la del **primer** addon de la
lista que la tenga, y Cinemeta va primero de serie. Solo así se ve la nota de
FilmAffinity en la ficha. Stremio no deja reordenar desde la app; la página lo hace con
la API de Stremio (`pagina/fix.js`) desde el propio navegador, sin servidor: solo habla
con Stremio y al terminar cierra la sesión que ha recibido.

- Solo cambian las fichas de las películas del catálogo; con el resto este addon no
  responde y Stremio sigue con Cinemeta.
- En la portada, las filas de este addon salen antes que las de Cinemeta.
- Si lo desinstalas o reinstalas, vuelve a pulsar **Fix Score**.

## Cómo funciona

`generar.py` escribe un addon estático en `docs/`, que GitHub Pages sirve tal cual (no
hay servidor). Tiene dos pasos, porque el primero es lento y el segundo no:

**Recorrer** (`generar.py --recorrer`, ~50 min): FilmAffinity → `datos/catalogo.json`.

1. Recorre el listado **entero** (todas las películas con ≥ 1.000 votos) y comprueba que
   el número de películas distintas coincide con el total que anuncia la web; si no, se
   para sin guardar nada.
2. Se queda con las de nota ≥ 6,0 y repite el recorrido por cada género (hasta nota 6).
3. Pasa cada película a ID de IMDb con Wikidata (propiedad P480 → P345). Las que no
   están ahí se buscan por título original y año en el buscador de IMDb; el resultado
   se guarda en `datos/imdb-extra.json` para no repetirlo. Ahí se puede corregir a mano
   un emparejamiento (`"id-web": "tt…"`).
4. Guarda en `datos/catalogo.json` cada película (título, año, nota, votos, IMDb y
   géneros). Va en git: se puede revisar y cada cambio queda en el historial.

**Publicar** (`generar.py`, ~4 min): `datos/catalogo.json` → `docs/`.

1. Descarga de Cinemeta la ficha de cada película y le añade la nota de FilmAffinity.
2. Escribe `docs/manifest.json`, los catálogos (general y por época, función
   `epocas()`) paginados de 100 en 100, las fichas en `docs/meta/movie/` y copia la
   página de instalación (`pagina/`).

## Actualizar

Lo hace GitHub Actions (`.github/workflows/actualizar.yml`):

- **Cada lunes**: recorre FilmAffinity, hace commit de `datos/` si ha cambiado y publica.
- **Con cada push a main** que toque el código, la página o `datos/`: solo publica, con
  los datos ya guardados (unos minutos).
- **A mano**: pestaña Actions → "Actualizar catálogo" → Run workflow; marcando
  "Recorrer FilmAffinity" recorre de nuevo antes de publicar.

`docs/` no se guarda en git. Si algo falla, la web sigue con la versión anterior.

En local, para probar:

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # la primera vez
.venv/bin/python generar.py              # publicar en docs/ con datos/catalogo.json
.venv/bin/python generar.py --recorrer   # recorrer FilmAffinity (~50 min, 1 petición cada 3 s)
```

Si la web corta (error 429, demasiadas peticiones; a 1 petición/s salta tras unas 1.000),
el script espera y reintenta. En local, si aun así se para, `--recorrer --reusar` retoma
desde la última fase guardada en vez de empezar de cero.
No bajar la pausa: el bloqueo afecta a toda la IP.
