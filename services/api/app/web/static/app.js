"use strict";
// Todo texto se inserta con textContent: nada de lo que llega se interpreta como HTML.
const $ = (id) => document.getElementById(id);
const form = $("caso");
const PARES = ["agudeza_visual", "presion_intraocular_mmHg", "excavacion_papilar", "segmento_anterior", "fondo_de_ojo"];
const NUMERICOS = ["presion_intraocular_mmHg", "excavacion_papilar"];
const LISTAS = ["sintomas", "antecedentes", "medicacion", "estudios"];
const ZONAS = ["alarmas", "casos", "biblio"];
let consulta = 0; // descarta las respuestas de una consulta anterior
const imagenes = {}; // SHA-256 de la imagen aceptada de cada ojo; null mientras se comprueba
let version = 0; // cambia con cada dato editado; una propuesta solo vale para los datos que la originaron

const EJEMPLO = {
  edad_rango: "60-69", sexo: "M", motivo_consulta: "Su óptico le notó daño en el nervio óptico.",
  sintomas: "tropieza con objetos a los lados", evolucion: "Lenta, sin dolor.", antecedentes: "hipertensión arterial",
  "agudeza_visual.OD": "20/25", "agudeza_visual.OI": "20/25", "presion_intraocular_mmHg.OD": "28",
  "presion_intraocular_mmHg.OI": "25", "excavacion_papilar.OD": "0.8", "excavacion_papilar.OI": "0.7",
  gonioscopia: "Ángulo abierto en ambos ojos", estudios: "Campo visual: escalón nasal en OD",
};

function crear(etiqueta, texto, clase) {
  const e = document.createElement(etiqueta);
  if (texto != null) e.textContent = texto;
  if (clase) e.className = clase;
  return e;
}

const valor = (nombre) => form.elements[nombre].value.trim();
const lineas = (nombre) => valor(nombre).split("\n").map((x) => x.trim()).filter(Boolean);

function leerDatos() {
  const examen = {};
  for (const campo of PARES) {
    const par = {};
    for (const ojo of ["OD", "OI"]) {
      const v = valor(`${campo}.${ojo}`);
      if (v) par[ojo] = NUMERICOS.includes(campo) ? Number(v) : v;
    }
    if (Object.keys(par).length) examen[campo] = par;
  }
  if (valor("gonioscopia")) examen.gonioscopia = valor("gonioscopia");
  const datos = { edad_rango: valor("edad_rango"), sexo: valor("sexo"), motivo_consulta: valor("motivo_consulta"), examen };
  if (valor("evolucion")) datos.evolucion = valor("evolucion");
  for (const campo of LISTAS) datos[campo] = lineas(campo);
  return datos;
}

function pregunta(datos) {
  const fondo = Object.values(datos.examen.fondo_de_ojo || {});
  return valor("pregunta") || [datos.motivo_consulta, ...datos.sintomas, ...fondo].join(". ").slice(0, 2000);
}

async function pedir(ruta, cuerpo) {
  const esArchivo = cuerpo instanceof Blob;
  let r;
  try {
    r = await fetch(ruta, cuerpo && { method: "POST", headers: { "Content-Type": esArchivo ? cuerpo.type : "application/json" }, body: esArchivo ? cuerpo : JSON.stringify(cuerpo) });
  } catch {
    throw new Error("No se pudo conectar con Medic IA.");
  }
  const datos = await r.json().catch(() => null);
  if (r.ok && datos) return datos;
  const detalle = datos && datos.detail;
  const texto = Array.isArray(detalle)
    ? "Revisá estos datos: " + detalle.map((d) => `${d.loc.slice(2).join(", ") || "consulta"} (${d.msg})`).join("; ")
    : detalle || "El servicio respondió con un error.";
  throw Object.assign(new Error(texto), { codigo: r.status });
}

function tabla(titulo, pares) {
  const t = crear("table");
  t.append(crear("caption", titulo));
  const cabeza = crear("tr");
  for (const x of ["Dato", "Este caso", "Caso anterior"]) {
    const th = crear("th", x);
    th.scope = "col";
    cabeza.append(th);
  }
  t.append(cabeza);
  for (const p of pares) {
    const fila = crear("tr");
    fila.append(crear("td", p.campo), crear("td", p.consulta ?? "no consta"), crear("td", p.caso ?? "no consta"));
    t.append(fila);
  }
  return t;
}

const NOMBRES = { fondo_de_ojo: "Fondo de ojo", oct: "OCT" };

function figura(ruta, pie) {
  const f = crear("figure");
  const img = crear("img");
  img.src = ruta;
  img.alt = pie;
  f.append(img, crear("figcaption", pie, "meta"));
  return f;
}

function pintarCasos(r) {
  const nodos = r.casos.map((c) => {
    const a = crear("article");
    a.append(crear("h3", `${c.diagnostico_confirmado} (${c.diagnostico_ojo})`),
      crear("p", `${c.caso_id}, caso inventado. Confirmación: ${c.forma_confirmacion}`, "meta"));
    const calidades = { no_evaluada: "calidad no evaluada", apta: "calidad apta", no_apta: "calidad no apta" };
    for (const i of c.imagenes) {
      a.append(figura(`/cases/${encodeURIComponent(c.caso_id)}/images/${encodeURIComponent(i.sha256)}`,
        `${NOMBRES[i.modalidad]}, ${i.ojo}. Dibujo sintético, ${calidades[i.calidad]}.`));
    }
    const x = c.comparacion;
    // Las diferencias van primero: es lo que evita confiar de mas en el parecido.
    for (const [titulo, pares] of [["Diferencias", x.diferencias], ["Coincidencias", x.coincidencias],
      ["Falta en alguno de los dos", x.sin_datos], ["Texto que el sistema no interpreta", x.texto_libre]]) {
      if (pares.length) a.append(tabla(titulo, pares));
    }
    return a;
  });
  return [...nodos, ...r.avisos.map((t) => crear("p", t)), crear("p", `Se compararon ${r.casos_consultados} casos.`, "meta")];
}

function botonesDePagina(f) {
  const zona = crear("div", null, "paginas");
  const vista = crear("div");
  vista.setAttribute("aria-live", "polite");
  let abierta = null;
  for (let n = f.pagina_inicio; n <= f.pagina_fin; n += 1) {
    const b = crear("button", `Ver página ${n} del original`, "secundario");
    b.type = "button";
    b.setAttribute("aria-expanded", "false");
    b.addEventListener("click", () => {
      for (const x of zona.querySelectorAll("button")) x.setAttribute("aria-expanded", "false");
      if (abierta === n) {
        abierta = null;
        return vista.replaceChildren();
      }
      abierta = n;
      b.setAttribute("aria-expanded", "true");
      const espera = crear("p", "Abriendo la página. La primera vez puede tardar unos segundos.", "meta");
      const enlace = crear("a");
      const img = crear("img");
      img.alt = `Página ${n} de ${f.documento}`;
      img.addEventListener("load", () => espera.remove());
      img.addEventListener("error", () => {
        if (abierta === n) vista.replaceChildren(crear("p", "No se pudo mostrar la página.", "error"));
      });
      img.src = `/bibliography/chunks/${encodeURIComponent(f.chunk_id)}/pages/${n}`;
      Object.assign(enlace, { href: img.src, target: "_blank", rel: "noopener", title: "Abrir en otra pestaña" });
      enlace.append(img);
      vista.replaceChildren(espera, enlace);
    });
    zona.append(b);
  }
  zona.append(vista);
  return zona;
}

function pintarBiblio(r) {
  const nodos = r.resultados.map((f) => {
    const a = crear("article");
    const paginas = f.pagina_inicio === f.pagina_fin ? `página ${f.pagina_inicio}` : `páginas ${f.pagina_inicio} a ${f.pagina_fin}`;
    const tipo = f.tipo === "case_report" ? "Reporte de un caso publicado" : "Libro, guía u otra fuente";
    const texto = crear("p", f.texto, "fragmento");
    texto.tabIndex = 0;
    a.append(crear("h3", f.documento), crear("p", [tipo, paginas, f.seccion.join(" > ")].filter(Boolean).join(". "), "meta"), texto, botonesDePagina(f));
    return a;
  });
  if (!nodos.length) nodos.push(crear("p", "No se encontró bibliografía relacionada."));
  return r.aviso ? [...nodos, crear("p", r.aviso)] : nodos;
}

async function cargarPreguntas() {
  const r = await fetch("/assistant/alarms/questions").catch(() => null);
  if (!r || !r.ok) return; // apagadas o sin conexion: el panel de alarmas lo explica al consultar
  for (const p of await r.json()) {
    const fila = crear("div", null, "pregunta");
    const opciones = crear("div", null, "opciones");
    const texto = crear("p", p.pregunta);
    texto.id = `pregunta-${p.id}`;
    opciones.setAttribute("role", "radiogroup");
    opciones.setAttribute("aria-labelledby", texto.id);
    for (const [v, nombre] of [["si", "Sí"], ["no", "No"], ["", "Sin responder"]]) {
      const etiqueta = crear("label");
      const boton = crear("input");
      Object.assign(boton, { type: "radio", name: `alarma.${p.id}`, value: v, defaultChecked: v === "" });
      etiqueta.append(boton, nombre);
      opciones.append(etiqueta);
    }
    fila.append(texto, opciones);
    $("preguntas").append(fila);
  }
  $("preguntas").hidden = false;
}

function leerRespuestas() {
  const respuestas = {};
  for (const b of $("preguntas").querySelectorAll("input:checked")) {
    if (b.value) respuestas[b.name.slice("alarma.".length)] = b.value === "si";
  }
  return respuestas;
}

function pintarAlarmas(r) {
  const nodos = r.alarmas.map((x) => {
    const a = crear("article");
    a.append(crear("h3", x.sospecha), crear("p", `Consta: ${x.datos.join(" / ")}`));
    return a;
  });
  if (!nodos.length) nodos.push(crear("p", "Ninguna alarma se activó. Esto no descarta una urgencia."));
  if (r.sin_responder.length) {
    const lista = crear("ul");
    lista.append(...r.sin_responder.map((p) => crear("li", p)));
    nodos.push(crear("h3", `Sin responder: ${r.sin_responder.length}`), lista);
  }
  return [...nodos, crear("p", r.aviso, "meta")];
}

async function mostrar(vigente, zona, promesa, pintar) {
  let nodos;
  let bien = true;
  try {
    nodos = pintar(await promesa);
  } catch (e) {
    const apagadas = zona === "alarmas" && e.codigo === 403;
    bien = apagadas;
    nodos = [crear("p", apagadas
      ? "Apagados: falta que un oftalmólogo apruebe las reglas. Este caso no se revisó en busca de urgencias."
      : e.message, apagadas ? "" : "error")];
  }
  if (vigente()) $(zona).replaceChildren(...nodos);
  return bien;
}

// --- Diagnosticos por IA y revision del medico. Solo si DIFFERENTIALS_DRAFT esta encendido. ---

function campo(texto, control) {
  const e = crear("label", texto);
  e.append(control);
  return e;
}

function selectorDeOjo() {
  const s = crear("select");
  for (const [v, t] of [["", "Elegir"], ["OD", "Derecho (OD)"], ["OI", "Izquierdo (OI)"], ["ambos", "Ambos"]]) {
    const o = crear("option", t);
    o.value = v;
    s.append(o);
  }
  return s;
}

const ROLES = { oftalmologo: "Oftalmólogo", residente: "Residente", pruebas: "Pruebas" };
const quien = (r) => `${ROLES[r.rol]} ${r.numero}${r.rol === "pruebas" ? " (no es una opinión médica)" : ""}`;

function campoRevisor() {
  const zona = crear("div", null, "fila");
  const rol = crear("select");
  for (const [v, t] of [["", "Elegir"], ...Object.entries(ROLES)]) {
    const o = crear("option", t);
    o.value = v;
    rol.append(o);
  }
  const numero = crear("input");
  Object.assign(numero, { type: "number", min: 1, max: 99, step: 1 });
  zona.append(campo("Quién revisa", rol), campo("Número (1 a 99)", numero));
  const leer = () => {
    if (rol.value && numero.value && numero.checkValidity()) return { rol: rol.value, numero: Number(numero.value) };
    (rol.value ? numero : rol).focus();
    throw new Error("Indicá quién revisa: el rol y un número de 1 a 99.");
  };
  return { zona, leer };
}

function campoDiagnostico(titulo) {
  const zona = crear("div", null, "fila");
  const nombre = crear("input");
  const ojo = selectorDeOjo();
  nombre.maxLength = 200;
  zona.append(campo(titulo, nombre), campo("Ojo", ojo));
  // null: vacio. Lanza un error si esta a medias.
  const leer = () => {
    const d = nombre.value.trim();
    if (!d && !ojo.value) return null;
    if (!d || !ojo.value) {
      (d ? ojo : nombre).focus();
      throw new Error(`${titulo}: completá el diagnóstico y el ojo.`);
    }
    return { diagnostico: d, ojo: ojo.value };
  };
  return { zona, leer, nombre };
}

function decisionDe(h, numero, grupo) {
  const zona = crear("div", null, "revision");
  const opciones = crear("div", null, "opciones");
  opciones.setAttribute("role", "radiogroup");
  opciones.setAttribute("aria-label", `Tu decisión sobre ${h.diagnostico}`);
  const correccion = campoDiagnostico("Diagnóstico corregido");
  const motivo = crear("input");
  motivo.maxLength = 2000;
  const porque = campo("Motivo (opcional)", motivo);
  correccion.zona.hidden = true;
  porque.hidden = true;
  let elegida = null;
  const botones = [["aceptada", "Aceptar"], ["editada", "Corregir"], ["rechazada", "Rechazar"]].map(([v, texto]) => {
    const etiqueta = crear("label");
    const b = crear("input");
    Object.assign(b, { type: "radio", name: `decision.${grupo}.${numero}`, value: v });
    b.addEventListener("change", () => {
      elegida = v;
      correccion.zona.hidden = v !== "editada";
      porque.hidden = v === "aceptada";
    });
    etiqueta.append(b, texto);
    opciones.append(etiqueta);
    return b;
  });
  zona.append(crear("strong", "Tu decisión"), opciones, correccion.zona, porque);
  const leer = () => {
    if (!elegida) {
      botones[0].focus();
      throw new Error(`Falta tu decisión sobre: ${h.diagnostico}.`);
    }
    const d = { hipotesis: numero, decision: elegida };
    if (elegida === "editada") {
      d.correccion = correccion.leer();
      if (!d.correccion) {
        correccion.nombre.focus();
        throw new Error(`Escribí la corrección de: ${h.diagnostico}.`);
      }
    }
    if (elegida !== "aceptada" && motivo.value.trim()) d.motivo = motivo.value.trim();
    return d;
  };
  return { zona, leer };
}

function pintarHipotesis(h) {
  const a = crear("article");
  a.append(crear("h3", `${h.diagnostico} (${h.ojo})`));
  for (const [titulo, lista] of [["En contra", h.en_contra], ["A favor", h.a_favor]]) {
    const ul = crear("ul");
    ul.append(...lista.map((e) => crear("li", [(e.dato ?? "No consta en el caso").replace(/\.$/, ""), e.explicacion && `La IA dice: ${e.explicacion}`].filter(Boolean).join(". "))));
    a.append(crear("h4", titulo), ul);
  }
  return a;
}

// Van despues de todos los diagnosticos: primero los casos comparados y al final la bibliografia.
function pintarReferencias(r) {
  if (!r.hipotesis.length) return [];
  const nombre = (id) => r.casos_consultados.find((c) => c.caso_id === id)?.diagnostico_confirmado ?? "";
  const nodos = [crear("h3", "Casos que señaló la IA")];
  for (const h of r.hipotesis) {
    nodos.push(crear("h4", `${h.diagnostico} (${h.ojo})`),
      crear("p", h.casos_similares.map((id) => `${id}: ${nombre(id)}`).join("; ") || "Ninguno."));
  }
  nodos.push(crear("h3", "Bibliografía sobre cada diagnóstico"));
  for (const h of r.hipotesis) {
    const fuentes = r.bibliografia.filter((f) => h.citas.includes(f.chunk_id));
    nodos.push(crear("h4", `${h.diagnostico} (${h.ojo})`));
    if (!fuentes.length) nodos.push(crear("p", "No se encontró."));
    for (const f of fuentes) nodos.push(crear("p", f.documento), botonesDePagina(f));
  }
  return nodos;
}

function pintarPropuesta(r, alGuardar = () => {}) {
  const avisos = crear("ul");
  avisos.append(...r.avisos.map((t) => crear("li", t)));
  const nodos = [avisos];
  if (r.estado === "abstencion") nodos.push(crear("p", `La IA no propone ningún diagnóstico: ${r.motivo_abstencion}`));
  const decisiones = r.hipotesis.map((h, i) => {
    const d = decisionDe(h, i + 1, r.trazabilidad?.run_id);
    const a = pintarHipotesis(h);
    a.append(d.zona);
    nodos.push(a);
    return d;
  });
  for (const [titulo, lista] of [["Datos que ayudarían", r.datos_faltantes], ["Limitaciones", r.limitaciones]]) {
    if (!lista.length) continue;
    const ul = crear("ul");
    ul.append(...lista.map((t) => crear("li", t)));
    nodos.push(crear("h3", titulo), ul);
  }
  if (!r.trazabilidad) return nodos; // no se uso ningun modelo: no hay propuesta que revisar

  const final = campoDiagnostico("Tu diagnóstico final (opcional)");
  const revisor = campoRevisor();
  const comentario = crear("textarea");
  Object.assign(comentario, { rows: 2, maxLength: 2000 });
  const guardar = crear("button", "Guardar mi revisión");
  guardar.type = "button";
  const estado = crear("p");
  estado.setAttribute("role", "status");
  guardar.addEventListener("click", async () => {
    guardar.disabled = true;
    try {
      const cuerpo = { decisiones: decisiones.map((d) => d.leer()), diagnostico_final: final.leer(), revisor: revisor.leer() };
      if (comentario.value.trim()) cuerpo.comentario = comentario.value.trim();
      const v = await pedir(`/assistant/differentials/${encodeURIComponent(r.trazabilidad.run_id)}/reviews`, cuerpo);
      estado.className = "";
      estado.textContent = `Revisión ${v.revisiones.length} guardada. No se puede borrar: para corregirla, cambiala y guardá otra.`;
      alGuardar(v);
    } catch (e) {
      estado.className = "error";
      estado.textContent = `No se guardó. ${e.message}`;
    }
    guardar.disabled = false;
  });
  const cierre = crear("div", null, "revision");
  cierre.append(final.zona, campo("Comentario (opcional)", comentario), revisor.zona,
    crear("p", "No escribas datos de una persona real, tampoco tu nombre: usá siempre el mismo rol y número.", "meta"), guardar, estado);
  nodos.push(crear("h3", "Tu revisión"), cierre, ...pintarReferencias(r),
    crear("p", `Modelo: ${r.trazabilidad.modelo}. Propuesta ${r.trazabilidad.run_id}.`, "meta"));
  return nodos;
}

function listaDe(textos) {
  const ul = crear("ul");
  ul.append(...textos.map((t) => crear("li", t)));
  return ul;
}

const conOjo = (d) => `${d.diagnostico} (${d.ojo})`;
const fechaLocal = (f) => new Date(f).toLocaleString("es", { dateStyle: "medium", timeStyle: "short" });

function pintarGuardado(r, alGuardar) {
  const nodos = [crear("h4", "El caso"), r.caso ? listaDe(r.caso_en_texto) : crear("p", "No se guardó: la propuesta es anterior a esa función."),
    ...r.imagenes.map((i) => figura(`/assistant/differentials/${encodeURIComponent(r.run_id)}/images/${i.ojo}`, `${NOMBRES[i.modalidad]}, ${i.ojo}. Dibujo sintético. La IA no lo vio.`)),
    crear("h4", `Lo que propuso la IA (${r.modelo})`),
    r.propuesta.length ? listaDe(r.propuesta.map(conOjo)) : crear("p", "No propuso ningún diagnóstico.")];
  if (!r.revisiones.length) nodos.push(crear("p", "Sin revisión del médico."));
  r.revisiones.forEach((v, i) => {
    const vigente = i === r.revisiones.length - 1 ? "vigente" : "reemplazada";
    nodos.push(crear("h4", `Revisión ${i + 1}, ${vigente}. ${quien(v.revisor)}. ${fechaLocal(v.fecha)}`));
    const lineasRevision = v.decisiones.map((d) => {
      const correccion = d.correccion ? `, corregida a ${conOjo(d.correccion)}` : `, ${d.decision}`;
      return `${conOjo(r.propuesta[d.hipotesis - 1])}${correccion}${d.motivo ? `. Motivo: ${d.motivo}` : ""}`;
    });
    lineasRevision.push(`Diagnóstico final: ${v.diagnostico_final ? conOjo(v.diagnostico_final) : "sin definir"}`);
    if (v.comentario) lineasRevision.push(`Comentario: ${v.comentario}`);
    nodos.push(listaDe(lineasRevision));
  });
  if (!r.caso) return nodos; // sin el caso no hay con que comparar la propuesta
  const revisar = crear("button", r.revisiones.length ? "Agregar otra revisión" : "Revisar esta propuesta");
  const zona = crear("div");
  revisar.type = "button";
  revisar.addEventListener("click", async () => {
    revisar.disabled = true;
    try {
      const guardada = await pedir(`/assistant/differentials/${encodeURIComponent(r.run_id)}`);
      zona.replaceChildren(...pintarPropuesta(guardada, alGuardar));
      revisar.hidden = true;
    } catch (e) {
      zona.replaceChildren(crear("p", e.message, "error"));
      revisar.disabled = false;
    }
  });
  return [...nodos, revisar, zona];
}

function pintarHistorial(lista) {
  if (!lista.length) return [crear("p", "Todavía no hay casos guardados.")];
  return lista.map((x) => {
    const a = crear("article");
    const resumen = crear("p", null, "meta");
    const resumir = (n, final, revisor) => {
      resumen.textContent = `${fechaLocal(x.fecha)}. ${n ? `Revisiones: ${n}. La última, de: ${quien(revisor)}` : "Sin revisar"}`
        + (final ? `. Diagnóstico final: ${conOjo(final)}` : "");
    };
    resumir(x.revisiones, x.diagnostico_final, x.revisor);
    const abrir = crear("button", "Ver detalle", "secundario");
    const detalle = crear("div");
    abrir.type = "button";
    abrir.setAttribute("aria-expanded", "false");
    abrir.addEventListener("click", async () => {
      const abierto = abrir.getAttribute("aria-expanded") === "true";
      abrir.setAttribute("aria-expanded", String(!abierto));
      abrir.textContent = abierto ? "Ver detalle" : "Ocultar detalle";
      detalle.replaceChildren();
      if (abierto) return;
      let nodos;
      try {
        nodos = pintarGuardado(await pedir(`/assistant/differentials/${encodeURIComponent(x.run_id)}/reviews`),
          (v) => resumir(v.revisiones.length, v.revisiones.at(-1).diagnostico_final, v.revisiones.at(-1).revisor));
      } catch (e) {
        nodos = [crear("p", e.message, "error")];
      }
      if (abrir.getAttribute("aria-expanded") === "true") detalle.replaceChildren(...nodos);
    });
    a.append(crear("h3", x.motivo_consulta ?? "Caso no guardado"), resumen, abrir, detalle);
    return a;
  });
}

async function prepararIA() {
  const r = await fetch("/assistant/differentials/status").catch(() => null);
  const ia = r && r.ok ? await r.json() : null;
  if (!ia || !ia.en_pantalla) return;
  $("ia-aviso").textContent = "Borrador para pruebas: ningún modelo evaluado es confiable. Uno omitió una urgencia en un caso de prueba.";
  const mostrarGasto = async () => {
    if (!ia.externo) return;
    const g = await pedir("/assistant/spending").catch(() => null);
    $("ia-externo").textContent = `El caso inventado sale de este equipo hacia ${ia.externo} (${ia.modelo}) y tiene costo. `
      + (g ? `Gasto del mes: USD ${Number(g.mes_usd).toFixed(2)} de ${Number(g.limite_usd).toFixed(2)}.` : "No se pudo consultar el gasto.");
    $("ia-externo").hidden = false;
  };
  await mostrarGasto();
  $("ia-panel").hidden = false;
  $("historial-seccion").hidden = false;
  $("ver-historial").addEventListener("click", () => mostrar(() => true, "historial", pedir("/assistant/differentials"), pintarHistorial));
  $("proponer").addEventListener("click", async () => {
    const datos = datosValidos();
    if (!datos) return;
    if (Object.values(imagenes).includes(null)) return avisar("Esperá a que termine de comprobarse la imagen.", true);
    const pedida = version;
    const enviadas = { ...imagenes };
    $("proponer").disabled = true;
    $("ia").replaceChildren(crear("p", (ia.externo ? `Esperando la respuesta de ${ia.externo}. `
      : "El modelo local está trabajando. Suele tardar entre 7 y 13 minutos en este equipo, según el caso. ")
      + "Si cambiás un dato o cerrás la página, la propuesta terminada queda en «Casos guardados»."));
    // El tiempo va en el boton: sigue a la vista si se cambia un dato, y no interrumpe a un lector de pantalla.
    const inicio = Date.now();
    const contar = () => {
      const s = Math.floor((Date.now() - inicio) / 1000);
      $("proponer").textContent = `Trabajando… ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
    };
    contar();
    const reloj = setInterval(contar, 1000);
    await mostrar(() => pedida === version, "ia", pedir("/assistant/differentials", { synthetic: true, datos, imagenes: enviadas }), (r) => pintarPropuesta(r));
    clearInterval(reloj);
    await mostrarGasto();
    $("proponer").textContent = "Proponer diagnósticos";
    $("proponer").disabled = false;
  });
}

function limpiar(texto) {
  for (const z of ZONAS) $(z).replaceChildren(crear("p", texto));
}

function avisar(texto, error = false) {
  $("estado").textContent = texto;
  $("estado").className = error ? "error" : "";
}

function datosValidos() {
  if (!form.elements.synthetic.checked) return avisar("Confirmá que el caso es inventado. No se admiten datos reales.", true);
  const malo = [...form.elements].find((e) => !e.checkValidity());
  if (malo || !valor("motivo_consulta")) {
    (malo || form.elements.motivo_consulta).focus();
    return avisar("Revisá el campo marcado: falta un dato o está fuera de rango.", true);
  }
  return leerDatos();
}

form.addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const datos = datosValidos();
  if (!datos) return;
  const numero = ++consulta;
  const vigente = () => numero === consulta;
  const caso = { synthetic: true, datos };
  $("buscar").disabled = true;
  avisar("Buscando…");
  limpiar("Buscando…");
  const similares = pedir("/cases/similar", caso);
  // Si el caso se rechaza, por ejemplo por un dato personal, su texto no se usa para buscar.
  const bibliografia = similares.catch((e) => {
    if (e.codigo === 422) throw new Error("No se buscó porque el caso fue rechazado.");
  }).then(() => pedir("/bibliography/search", { pregunta: pregunta(datos), limite: 8 }));
  const bien = await Promise.all([
    mostrar(vigente, "alarmas", pedir("/assistant/alarms", { ...caso, respuestas: leerRespuestas() }), pintarAlarmas),
    mostrar(vigente, "casos", similares, pintarCasos),
    mostrar(vigente, "biblio", bibliografia, pintarBiblio),
  ]);
  $("buscar").disabled = false;
  if (numero === consulta) avisar(bien.every(Boolean) ? "Consulta terminada." : "La consulta terminó con errores.", !bien.every(Boolean));
});

form.addEventListener("input", () => {
  version += 1;
  $("ia").replaceChildren();
  if (!consulta) return;
  consulta += 1; // una respuesta en camino ya no corresponde a estos datos
  limpiar("Los datos cambiaron. Volvé a buscar.");
  avisar("");
});

// La hoja reemplaza todo el formulario: mezclar dos casos seria peor que volver a escribir uno.
function completar(hoja) {
  form.reset();
  for (const [nombre, v] of Object.entries(hoja.campos)) form.elements[nombre].value = v;
  form.dispatchEvent(new Event("input"));
  const n = Object.keys(hoja.campos).length;
  const nodos = [crear("p", `Se completaron ${n} campos. Compará cada uno con la hoja antes de consultar.`), ...hoja.avisos.map((t) => crear("p", t))];
  if (hoja.no_cargado.length) nodos.push(crear("p", "No se cargó, revisalo a mano:"), listaDe(hoja.no_cargado));
  $("hoja").replaceChildren(...nodos);
}

$("cargar-pdf").addEventListener("click", () => $("archivo-pdf").click());
$("archivo-pdf").addEventListener("change", async () => {
  const archivo = $("archivo-pdf").files[0];
  if (!archivo) return;
  $("cargar-pdf").disabled = true;
  try {
    completar(await pedir("/cases/sheet", new Blob([archivo], { type: "application/pdf" })));
  } catch (e) {
    $("hoja").replaceChildren(crear("p", `${e.message}. El formulario no cambió.`, "error"));
  }
  $("archivo-pdf").value = ""; // permite volver a elegir el mismo archivo
  $("cargar-pdf").disabled = false;
});

// --- Imagen del fondo de cada ojo: se comprueba en el servidor; no cambia los resultados. ---

function prepararImagen(zona) {
  const ojo = zona.dataset.ojo;
  const nombre = ojo === "OD" ? "ojo derecho" : "ojo izquierdo";
  const elegir = crear("button", "Agregar imagen", "secundario");
  const quitar = crear("button", "Quitar", "secundario");
  const archivo = crear("input");
  const vista = crear("div");
  let turno = 0; // descarta una respuesta que llega despues de quitar la imagen o cambiar de caso
  let url = null;
  const vaciar = (nodos = []) => {
    turno += 1;
    delete imagenes[ojo];
    if (url) URL.revokeObjectURL(url);
    url = null;
    quitar.hidden = true;
    elegir.textContent = "Agregar imagen";
    vista.replaceChildren(...nodos);
  };
  elegir.type = quitar.type = "button";
  elegir.setAttribute("aria-label", `Agregar o cambiar la imagen, ${nombre}`);
  quitar.setAttribute("aria-label", `Quitar la imagen, ${nombre}`);
  Object.assign(archivo, { type: "file", accept: "image/png,image/jpeg", hidden: true });
  vista.setAttribute("role", "status");
  elegir.addEventListener("click", () => archivo.click());
  quitar.addEventListener("click", () => {
    vaciar();
    elegir.focus();
  });
  archivo.addEventListener("input", (ev) => ev.stopPropagation()); // no cambia los datos que se consultan
  archivo.addEventListener("change", async () => {
    const elegido = archivo.files[0];
    if (!elegido) return;
    vaciar([crear("p", "Comprobando la imagen…", "meta")]); // si se rechaza, no queda la anterior como si fuera la nueva
    archivo.value = "";
    imagenes[ojo] = null;
    const pedida = turno;
    try {
      const r = await pedir(`/cases/image?ojo=${ojo}`, elegido);
      if (pedida !== turno) return;
      imagenes[ojo] = r.sha256;
      url = URL.createObjectURL(elegido);
      const img = crear("img");
      img.src = url;
      img.alt = `Fondo de ojo, ${nombre}. Dibujo sintético.`;
      vista.replaceChildren(img, crear("p", r.aviso, "meta"));
      quitar.hidden = false;
      elegir.textContent = "Cambiar imagen";
    } catch (e) {
      if (pedida === turno) vaciar([crear("p", `${e.message.replace(/\.$/, "")}. No se cargó.`, "error")]);
    }
  });
  form.addEventListener("reset", () => vaciar()); // otro caso: su imagen no puede quedar
  quitar.hidden = true;
  zona.append(elegir, quitar, archivo, vista);
}

document.querySelectorAll(".imagen").forEach(prepararImagen);

$("ejemplo").addEventListener("click", () => {
  form.reset();
  $("hoja").replaceChildren();
  for (const [nombre, v] of Object.entries(EJEMPLO)) form.elements[nombre].value = v;
  form.elements.synthetic.checked = true;
  form.dispatchEvent(new Event("input"));
});

cargarPreguntas();
prepararIA();
