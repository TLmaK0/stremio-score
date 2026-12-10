# stremio-score

Addon de Stremio con un catálogo **"Mejor valoradas"**: películas ordenadas por nota
media de mejor a peor, con filtro por género.

Además, un catálogo por época (cada uno es una fila en la portada de Stremio y también
tiene filtro por género): de 5 en 5 años desde 1990 (2025–2026, 2020–2024… 1990–1994),
años 80, 70 y 60, y "Antes de 1960".

- Nota media **≥ 6,0** y **más de 1.000 votos**.
- Solo películas: sin documentales, series ni telefilms.
- Da también la ficha de cada película del catálogo: la de Cinemeta con la nota de
  FilmAffinity al principio de la sinopsis y como enlace junto a la de IMDb. Los enlaces
  para verla salen de los addons que tengas instalados.

## Instalar

En Stremio → Addons → buscador, pega:

```
https://tlmak0.github.io/stremio-score/manifest.json
```

Va a la cuenta, así que aparece en todos los aparatos con esa cuenta (en la tele basta
con entrar con la misma cuenta).

### Ver la nota de FilmAffinity en la ficha: poner el addon antes que Cinemeta

Stremio no mezcla fichas: al abrir una película usa la del **primer** addon de la lista
que la tenga, y Cinemeta va primero de serie. Para ver la nota de FilmAffinity hay que
subir este addon por encima de Cinemeta. Stremio no deja hacerlo desde la app, así que
se usa una herramienta externa:

1. Instala el addon como arriba.
2. Abre [Stremio Addon Manager](https://stremio-addon-manager.vercel.app) (código en
   [pancake3000/stremio-addon-manager](https://github.com/pancake3000/stremio-addon-manager);
   no es oficial de Stremio) e inicia sesión con tu cuenta de Stremio.
3. Arrastra **Score** por encima de **Cinemeta** y guarda los cambios en la cuenta.
4. Cierra y vuelve a abrir Stremio en cada aparato (también en la tele).

Notas:

- Solo cambian las fichas de las películas del catálogo; con el resto este addon no
  responde y Stremio sigue con Cinemeta.
- En la portada, las filas de este addon pasan a salir antes que las de Cinemeta.
- Si reinstalas el addon vuelve al final de la lista: hay que repetir el paso 3.
- Para deshacerlo, vuelve a subir Cinemeta al principio con la misma herramienta.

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
4. Descarga de Cinemeta la ficha de cada película y le añade la nota de FilmAffinity.
5. Escribe `docs/manifest.json`, los catálogos (general y por época, función
   `epocas()`) paginados de 100 en 100 y las fichas en `docs/meta/movie/`.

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
