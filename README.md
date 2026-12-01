# stremio-score

Addon de Stremio con un catálogo **"Mejor valoradas"**: películas ordenadas por nota
media de mejor a peor, con filtro por género.

- Nota media **≥ 6,0** y **más de 1.000 votos**.
- Solo películas: sin documentales, series ni telefilms.
- Solo da el catálogo: al abrir una película, Stremio pone la ficha (Cinemeta) y los
  enlaces salen de los addons que tengas instalados.

## Instalar

En Stremio → Addons → buscador, pega:

```
https://tlmak0.github.io/stremio-score/manifest.json
```

Va a la cuenta, así que aparece en todos los aparatos con esa cuenta.

## Cómo funciona

`generar.py` lee el top de FilmAffinity y escribe un addon estático en `docs/`, que
GitHub Pages sirve tal cual (no hay servidor).

1. Recorre el listado **entero** (todas las películas con ≥ 1.000 votos) y comprueba que
   el número de películas distintas coincide con el total que anuncia la web; si no, se
   para sin publicar nada.
2. Se queda con las de nota ≥ 6,0 y repite el recorrido por cada género (hasta nota 6).
3. Pasa cada película a ID de IMDb con Wikidata (propiedad P480 → P345). Las que no
   están ahí se buscan por título original y año en el buscador de IMDb; el resultado
   se guarda en `datos/imdb-extra.json` para no repetirlo. Ahí se puede corregir a mano
   un emparejamiento (`"id-web": "tt…"`).
4. Escribe `docs/manifest.json` y los catálogos paginados de 100 en 100.

`datos/peliculas.json` es el volcado completo (título, año, nota, votos, IMDb) para revisar.

## Actualizar

Lo hace GitHub Actions (`.github/workflows/actualizar.yml`) cada lunes, y a mano desde
la pestaña Actions → "Actualizar catálogo" → Run workflow. El job ejecuta `generar.py`,
publica `docs/` en GitHub Pages (no se guarda en git), hace commit de
`datos/imdb-extra.json` si ha cambiado y deja `datos/peliculas.json` como artefacto del job.
Si falla, la web sigue con la versión anterior.

En local, para probar:

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # la primera vez
.venv/bin/python generar.py      # ~50 min, 1 petición cada 3 s
```

Si la web corta (error 429, demasiadas peticiones; a 1 petición/s salta tras unas 1.000),
el script espera y reintenta. En local, si aun así se para, `generar.py --reusar` retoma
desde la última fase guardada en vez de empezar de cero.
No bajar la pausa: el bloqueo afecta a toda la IP.
