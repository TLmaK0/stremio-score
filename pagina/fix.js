// Pone Score justo antes de Cinemeta en la lista de addons de la cuenta de Stremio
// (y lo instala, o lo actualiza a la última versión del manifest).
// Stremio usa la ficha del PRIMER addon de la lista que la tenga: si Score va detrás de
// Cinemeta, su ficha (con la nota de FilmAffinity) no se ve nunca.
// Todo ocurre en el navegador: habla solo con Stremio y con el manifest de Score.
// Sin contraseña: se usa el mismo enlace de aparatos que las apps de tele de Stremio
// (link.stremio.com): la página pide un código, la persona lo aprueba en la web de
// Stremio y la página recibe una sesión, que cierra al terminar.

const API = "https://api.strem.io/api/";
const LINK = "https://link.stremio.com/api/v2/";
const ESPERA_MAX = 10 * 60 * 1000;   // lo que se espera a que se apruebe el código
const CADA = 3000;
const SCORE = "org.tlmak0.score";
const CINEMETA = "com.linvo.cinemeta";

function ordenar(addons, manifest, url) {
  const id = (a) => a && a.manifest && a.manifest.id;
  const previo = addons.find((a) => id(a) === SCORE);
  const score = {
    transportName: "http",
    flags: { official: false, protected: false },
    ...(previo || {}),
    transportUrl: (previo && previo.transportUrl) || url,
    manifest,
  };
  const resto = addons.filter((a) => id(a) !== SCORE);
  let i = resto.findIndex((a) => id(a) === CINEMETA);
  if (i < 0) i = 0;
  return { addons: [...resto.slice(0, i), score, ...resto.slice(i)], instalado: !previo };
}

async function api(metodo, cuerpo) {
  const r = await fetch(API + metodo, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(cuerpo),
  });
  const d = await r.json();
  if (d.error) throw new Error(d.error.message || "Error de Stremio");
  return d.result;
}

async function link(metodo, params) {
  const r = await fetch(LINK + metodo + "?" + new URLSearchParams(params));
  return r.json();
}

// Pide un código de enlace, se lo pasa a mostrar(enlace, codigo, qr) y espera a que se apruebe.
async function conectar(mostrar, esperar = (ms) => new Promise((ok) => setTimeout(ok, ms))) {
  const c = await link("create", { type: "Create" });
  if (!c.result || !c.result.code) throw new Error("Stremio no ha dado un código de enlace");
  mostrar(c.result.link, c.result.code, c.result.qrcode);
  const fin = Date.now() + ESPERA_MAX;
  while (Date.now() < fin) {
    await esperar(CADA);
    const r = await link("read", { type: "Read", code: c.result.code }).catch(() => ({}));
    if (r.result && r.result.authKey) return r.result.authKey;   // aprobado
  }
  throw new Error("el código ha caducado sin aprobarse; vuelve a pulsar el botón");
}

async function fixScore(authKey, aviso) {
  const url = new URL("manifest.json", location.href).href;
  try {
    aviso("Leyendo tus addons…");
    const { addons } = await api("addonCollectionGet", { type: "AddonCollectionGet", authKey, update: true });
    const manifest = await (await fetch(url, { cache: "no-store" })).json();
    const nuevo = ordenar(addons, manifest, url);
    aviso("Guardando el nuevo orden…");
    const r = await api("addonCollectionSet", { type: "AddonCollectionSet", authKey, addons: nuevo.addons });
    if (r && r.success === false) throw new Error(r.error || "Stremio no aceptó la lista");
    const final = (await api("addonCollectionGet", { type: "AddonCollectionGet", authKey, update: true })).addons;
    const ids = final.map((a) => a.manifest.id);
    const iS = ids.indexOf(SCORE), iC = ids.indexOf(CINEMETA);
    if (iS < 0 || (iC >= 0 && iS > iC)) throw new Error("Stremio guardó la lista, pero Score no quedó antes de Cinemeta");
    return { instalado: nuevo.instalado, nombres: final.map((a) => a.manifest.name) };
  } finally {
    // cerrar esta sesión: la clave deja de valer (las sesiones de tus aparatos no se tocan)
    api("logout", { type: "Logout", authKey }).catch(() => {});
  }
}

if (typeof module !== "undefined") module.exports = { ordenar, conectar };
