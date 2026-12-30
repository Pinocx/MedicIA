"use strict";
// Todo texto se inserta con textContent: nada de lo que llega se interpreta como HTML.
const $ = (id) => document.getElementById(id);
const DECISIONES = [["no_es_paciente", "No es de un paciente"], ["excluir", "Excluir la página"]];
const NOMBRES = { fecha: "una fecha", nombre: "un nombre", documento: "un número de documento", direccion: "una dirección", contacto: "un dato de contacto" };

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
    throw new Error("No se pudo conectar con Medic IA.");
  }
  const datos = await r.json().catch(() => null);
  if (r.ok && datos) return datos;
  throw new Error((datos && typeof datos.detail === "string" && datos.detail) || "El servicio respondió con un error.");
}

function resumir(lista) {
  const faltan = lista.reduce((n, d) => n + d.pendientes, 0);
  const listos = lista.filter((d) => !d.pendientes).length;
  $("estado").className = "";
  if (!lista.length) $("estado").textContent = "No hay documentos marcados.";
  else $("estado").textContent = `Páginas sin decidir: ${faltan}. Documentos listos para indexar: ${listos} de ${lista.length}.`;
}

function pintarPagina(d, p, cabecera) {
  const a = crear("article");
  const ruta = `/bibliography/flagged/${encodeURIComponent(d.id)}/pages/${p.pagina}`;
  const resultado = crear("p", null, "meta");
  resultado.setAttribute("role", "status");
  const mostrar = (decision) => {
    const nombre = DECISIONES.find(([v]) => v === decision);
    resultado.className = "meta";
    resultado.textContent = nombre ? `Decidido: ${nombre[1]}. Podés cambiarlo.` : "Sin decidir.";
  };
  const enlace = crear("a");
  const img = crear("img");
  img.alt = `Página ${p.pagina} de ${d.archivo}`;
  img.loading = "lazy";
  img.src = ruta;
  Object.assign(enlace, { href: ruta, target: "_blank", rel: "noopener", title: "Abrir en otra pestaña" });
  enlace.append(img);
  img.addEventListener("error", () => enlace.replaceWith(crear("p", "No se pudo mostrar la página.", "error")));
  const botones = crear("div", null, "cargas");
  for (const [valor, texto] of DECISIONES) {
    const b = crear("button", texto, "secundario");
    b.type = "button";
    b.addEventListener("click", async () => {
      for (const x of botones.children) x.disabled = true;
      try {
        const lista = await pedir(ruta, { decision: valor });
        mostrar(valor);
        cabecera(lista.find((x) => x.id === d.id));
        resumir(lista);
      } catch (e) {
        resultado.className = "error";
        resultado.textContent = `No se guardó. ${e.message}`;
      }
      for (const x of botones.children) x.disabled = false;
    });
    botones.append(b);
  }
  mostrar(p.decision);
  a.append(crear("h3", `Página ${p.pagina}`), crear("p", `Puede tener ${p.tipos.map((t) => NOMBRES[t] ?? t).join(" y ")} de un paciente.`),
    enlace, botones, resultado);
  return a;
}

function pintarDocumento(d) {
  const s = crear("details", null, "documento");
  const titulo = crear("summary");
  const cabecera = (x) => {
    titulo.textContent = `${x.archivo.split("/").pop()} (${x.total_paginas} páginas): ${x.pendientes ? `faltan ${x.pendientes}` : "listo para indexar"}`;
  };
  cabecera(d);
  s.append(titulo);
  // Las paginas se piden al abrir: dibujar las de un libro grande tarda.
  s.addEventListener("toggle", () => {
    if (s.open && s.children.length === 1) s.append(...d.paginas.map((p) => pintarPagina(d, p, cabecera)));
  });
  return s;
}

pedir("/bibliography/flagged").then((lista) => {
  resumir(lista);
  $("documentos").replaceChildren(...lista.map(pintarDocumento));
}).catch((e) => {
  $("estado").className = "error";
  $("estado").textContent = e.message;
});
