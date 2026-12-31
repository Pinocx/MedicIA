"use strict";
// Todo texto se inserta con textContent: nada de lo que llega se interpreta como HTML.
const $ = (id) => document.getElementById(id);
const colas = new Map(); // item -> ultimo envio, para que lleguen en orden
const fallidos = new Map(); // item -> funcion que lo reintenta
const respondidos = new Set();
let total = 0;
let pendientes = 0;

function crear(etiqueta, texto, clase) {
  const e = document.createElement(etiqueta);
  if (texto != null) e.textContent = texto;
  if (clase) e.className = clase;
  return e;
}

async function pedir(ruta, cuerpo) {
  let r;
  try {
    r = await fetch(ruta, cuerpo && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cuerpo) });
  } catch {
    throw new Error("No hay conexión.");
  }
  if (r.status === 204) return null;
  const datos = await r.json().catch(() => null);
  if (r.ok && datos) return datos;
  const e = new Error((datos && typeof datos.detail === "string" && datos.detail) || "El servicio respondió con un error.");
  e.estado = r.status;
  throw e;
}

function informar() {
  const e = $("estado");
  e.className = "";
  if (pendientes) e.textContent = "Guardando…";
  else if (fallidos.size) {
    e.className = "error";
    e.textContent = `Sin guardar: ${fallidos.size}. `;
    const b = crear("button", "Reintentar", "secundario");
    b.addEventListener("click", () => [...fallidos.values()].forEach((f) => f()));
    e.append(b);
  } else e.textContent = `Todo guardado. Respondidas: ${respondidos.size} de ${total}. Puede seguir otro día.`;
}

function pintarItem(item, previa, alCambiar) {
  const f = crear("fieldset", null, "item");
  const texto = crear("div");
  const p = crear("p");
  if (item.etiqueta) p.append(crear("span", item.etiqueta, "etiqueta"), " ");
  p.append(crear("span", item.texto));
  texto.append(p);
  if (item.detalle) texto.append(crear("p", item.detalle, "detalle"));
  f.append(texto);
  const opciones = crear("div", null, "opciones");
  const radios = item.opciones.map(([valor, nombre]) => {
    const l = crear("label");
    const r = crear("input");
    Object.assign(r, { type: "radio", name: item.id, value: valor, checked: previa?.valor === valor });
    r.setAttribute("aria-label", `${nombre}: ${item.texto}`);
    l.append(r, nombre);
    opciones.append(l);
    return r;
  });
  f.append(opciones);
  let comentario = null;
  if (item.comentario) {
    comentario = crear("textarea");
    Object.assign(comentario, { maxLength: 1000, rows: 1, placeholder: item.opciones.length ? "Correcciones (opcional)" : "Su respuesta", value: previa?.comentario || "" });
    comentario.setAttribute("aria-label", `Comentario: ${item.texto}`);
    f.append(comentario);
  }
  const error = crear("p", null, "error");
  error.setAttribute("role", "alert");
  f.append(error);

  const actual = () => ({ item: item.id, valor: radios.find((r) => r.checked)?.value ?? null, comentario: comentario?.value ?? "" });
  const marcar = () => {
    const a = actual();
    if (a.valor || a.comentario.trim()) respondidos.add(item.id);
    else respondidos.delete(item.id);
    alCambiar();
  };
  const guardar = () => {
    const cuerpo = actual();
    pendientes += 1;
    informar();
    const envio = (colas.get(item.id) || Promise.resolve()).then(async () => {
      try {
        await pedir("/api/respuestas", cuerpo);
        fallidos.delete(item.id);
        error.textContent = "";
        marcar();
      } catch (e) {
        fallidos.set(item.id, guardar);
        error.textContent = e.estado === 401 ? "La sesión venció. Copie lo que escribió, recargue la página y vuelva a entrar." : e.message;
      }
      pendientes -= 1;
      informar();
    });
    colas.set(item.id, envio);
  };
  let espera;
  radios.forEach((r) => r.addEventListener("change", guardar));
  comentario?.addEventListener("input", () => { fallidos.set(item.id, guardar); clearTimeout(espera); espera = setTimeout(guardar, 1500); });
  comentario?.addEventListener("change", () => { clearTimeout(espera); guardar(); });
  marcar();
  return f;
}

function pintarCaso(c) {
  const d = crear("div");
  for (const [nombre, valor] of c.datos) {
    const p = crear("p");
    p.append(crear("strong", `${nombre}: `), valor);
    d.append(p);
  }
  if (c.ojos.length) {
    const t = crear("table");
    for (const [i, fila] of [["", "Derecho (OD)", "Izquierdo (OI)"], ...c.ojos].entries()) {
      const tr = crear("tr");
      fila.forEach((x, j) => tr.append(crear(i && j ? "td" : "th", x)));
      t.append(tr);
    }
    d.append(t);
  }
  return d;
}

function pintarParte(parte, respuestas) {
  const s = crear("section");
  s.append(crear("h2", parte.titulo), ...parte.intro.map((x) => crear("p", x)));
  for (const b of parte.bloques) {
    const d = crear("details");
    const cuenta = crear("span", null, "cuenta");
    const titulo = crear("summary", `${b.titulo} `);
    titulo.append(cuenta);
    d.append(titulo);
    if (b.caso) d.append(pintarCaso(b.caso));
    const contar = () => { cuenta.textContent = `(${b.items.filter((i) => respondidos.has(i.id)).length} de ${b.items.length})`; };
    let grupo = null;
    for (const i of b.items) {
      if (i.grupo && i.grupo !== grupo) d.append(crear("h3", i.grupo));
      grupo = i.grupo;
      d.append(pintarItem(i, respuestas[i.id], contar));
    }
    total += b.items.length;
    s.append(d);
  }
  return s;
}

async function abrir() {
  try {
    const r = await pedir("/api/contenido");
    total = 0;
    respondidos.clear();
    $("entrada").hidden = true;
    $("salir").hidden = false;
    $("quien").textContent = `Revisa: ${r.revisor}`;
    $("contenido").replaceChildren(...r.contenido.partes.map((p) => pintarParte(p, r.respuestas)));
    informar();
  } catch (e) {
    $("entrada").hidden = false;
    if (e.estado !== 401) $("error").textContent = e.message;
  }
}

$("entrada").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  $("error").textContent = "";
  try {
    await pedir("/api/entrar", { clave: $("clave").value });
    $("clave").value = "";
    await abrir();
  } catch (e) {
    $("error").textContent = e.message;
  }
});
$("salir").addEventListener("click", async () => {
  if ((pendientes || fallidos.size) && !confirm("Hay respuestas sin guardar. ¿Salir igual?")) return;
  try {
    await pedir("/api/salir", {});
    fallidos.clear();
    location.reload();
  } catch (e) {
    $("estado").textContent = e.message;
  }
});
addEventListener("beforeunload", (ev) => { if (pendientes || fallidos.size) ev.preventDefault(); });
abrir();
