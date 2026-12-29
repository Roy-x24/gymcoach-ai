'use strict';
/* GymCoach AI – entrenos más inteligentes: calentamiento y estiramientos, cambio de ejercicio
 * por uno equivalente y semana de descarga. Usa utilidades globales de app.js y entreno.js. */

// ------------------------------------------------------- calentamiento / estiramientos
let datosExtras = null;
const MAX_GRUPOS_EXTRAS = 3;

async function cargarExtras() {
  if (datosExtras) return datosExtras;
  try {
    const respuesta = await fetch('/static/calentamiento.json', { credentials: 'same-origin' });
    datosExtras = respuesta.ok ? await respuesta.json() : { general: [], grupos: {} };
  } catch { datosExtras = { general: [], grupos: {} }; }
  return datosExtras;
}

/** Calentamiento (general + 1 por grupo) y estiramientos (hasta 2 por grupo) según lo que se entrena. */
async function extrasDelDia(dia) {
  const datos = await cargarExtras();
  const grupos = [...new Set(dia.ejercicios.map((e) => e.grupo_muscular))].slice(0, MAX_GRUPOS_EXTRAS);
  const de = (grupo, tipo) => datos.grupos[grupo]?.[tipo] ?? [];
  return {
    calentamiento: [...datos.general, ...grupos.flatMap((g) => de(g, 'calentamiento').slice(0, 1))],
    estiramientos: grupos.flatMap((g) => de(g, 'estiramientos').slice(0, 2)),
  };
}

/** Pantalla de calentamiento o de estiramientos dentro del entreno guiado. */
function pintarExtras(tipo) {
  const items = entreno.extras?.[tipo] ?? [];
  const calentamiento = tipo === 'calentamiento';
  const filas = items.map((item) => {
    const marca = el('span', { class: 'extra-marca', 'aria-hidden': 'true' }, icono('vacio'));
    const fila = el('button', { type: 'button', class: 'extra-fila', 'aria-pressed': 'false' }, marca,
      el('span', { class: 'extra-texto' }, el('b', {}, item.nombre), el('small', {}, item.detalle)),
      el('span', { class: 'extra-tiempo' }, `${item.segundos} s`));
    const ver = el('button', { type: 'button', class: 'extra-ver', 'aria-label': `Ver cómo se hace: ${item.nombre}` }, 'Ver');
    ver.addEventListener('click', () => abrirDemoExtra(item, calentamiento));
    fila.addEventListener('click', () => {
      const hecho = fila.getAttribute('aria-pressed') !== 'true';
      fila.setAttribute('aria-pressed', String(hecho));
      marca.replaceChildren(icono(hecho ? 'hecho' : 'vacio'));
    });
    return el('div', { class: 'extra-item' }, fila, ver);
  });
  const seguir = calentamiento ? comenzarSeries : terminarEntreno;
  $('#entreno-cuerpo').replaceChildren(
    el('div', { class: 'entreno-extras' },
      el('span', { class: 'hoy-etiqueta' }, calentamiento ? 'Calentamiento' : 'Estiramientos'),
      el('h3', {}, calentamiento ? 'Prepara el cuerpo' : 'Baja el pulso y estira'),
      el('p', { class: 'suave' }, calentamiento
        ? 'Unos minutos antes de empezar reducen el riesgo de molestias. Marca cada movimiento al terminarlo.'
        : 'Mantén cada estiramiento sin rebotes y respirando con calma.'),
      el('div', { class: 'extra-lista' }, filas)),
    el('div', { class: 'entreno-acciones' },
      botonAccionEntreno(calentamiento ? 'Empezar entreno' : 'Terminar', 'primario grande', seguir),
      botonAccionEntreno(calentamiento ? 'Saltar calentamiento' : 'Saltar estiramientos', 'secundario', seguir)));
}

/** Ficha con la animación de un movimiento de calentamiento o estiramiento. */
function abrirDemoExtra(item, calentamiento) {
  $('#ficha-titulo').textContent = item.nombre;
  const tipo = $('#ficha-grupo');
  tipo.textContent = calentamiento ? 'Calentamiento' : 'Estiramiento';
  tipo.className = 'grupo';
  const demo = crearDemo(item.nombre, calentamiento ? 'Muévete suave y sin rebotes.' : 'Mantén la posición y respira con calma.');
  $('#ficha-cuerpo').replaceChildren(...[
    demo,
    el('div', { class: 'ficha-que-es' }, el('h3', {}, 'Cómo se hace'), el('p', {}, item.detalle)),
    el('p', { class: 'ficha-volumen' }, 'Duración: ', el('b', {}, `${item.segundos} segundos`)),
    el('p', { class: 'nota' }, 'Si sientes dolor, detente y consulta a un profesional.'),
  ].filter(Boolean));
  abrirDialogo($('#dialogo-ficha'));
}

// ---------------------------------------------------------------- cambio de ejercicio
/** Abre el diálogo de alternativas; `despues(rutina, nuevoId)` se llama tras guardar el cambio. */
async function abrirCambio(dia, ejercicio, despues) {
  const lista = $('#cambio-lista');
  $('#cambio-titulo').textContent = `Cambiar «${ejercicio.nombre}»`;
  lista.replaceChildren(el('p', { class: 'suave' }, 'Buscando alternativas…'));
  abrirDialogo($('#dialogo-cambio'));
  let alternativas;
  try {
    ({ alternativas } = await api(`/rutina/alternativas?dia=${encodeURIComponent(dia)}&ejercicio_id=${ejercicio.ejercicio_id}`));
  } catch (error) { $('#dialogo-cambio').close(); manejarError(error); return; }
  if (!alternativas.length) {
    lista.replaceChildren(el('p', { class: 'suave' }, 'No hay otro ejercicio equivalente con tu equipo y nivel.'));
    return;
  }
  lista.replaceChildren(...alternativas.map((alt) => {
    const boton = el('button', { type: 'button', class: `alternativa g-${alt.grupo_muscular}` },
      el('b', {}, alt.nombre),
      el('span', { class: 'alternativa-meta' }, `${etiqueta(alt.equipo)} · ${etiqueta(alt.nivel)}${alt.medida === 'segundos' ? ' · por tiempo' : ''}`));
    boton.addEventListener('click', async () => {
      const rutina = await conBoton(boton, () => api('/rutina/cambiar', {
        metodo: 'POST', cuerpo: { dia, ejercicio_id: ejercicio.ejercicio_id, nuevo_id: alt.id },
      }));
      if (!rutina) return;
      invalidarCargas();
      $('#dialogo-cambio').close();
      avisar(`Cambiaste a «${alt.nombre}».`);
      despues(rutina, alt.id);
    });
    return boton;
  }));
}

/** Botón de cambio junto a cada ejercicio de «Mi rutina». */
function botonCambiar(dia, ejercicio) {
  const boton = el('button', { type: 'button', class: 'boton-cambiar', title: 'Cambiar por otro ejercicio', 'aria-label': `Cambiar ${ejercicio.nombre}` }, icono('cambiar'));
  boton.addEventListener('click', () => abrirCambio(dia, ejercicio, () => { cargarRutina(); mostrarHoy(); }));
  return boton;
}

/** Sustituye en el entreno en curso las series del ejercicio cambiado (solo si aún no empezó). */
function alCambiarEnEntreno(rutina, nuevoId) {
  const dia = rutina.dias.find((d) => d.dia === entreno.dia.dia);
  const nuevo = dia?.ejercicios.find((e) => e.ejercicio_id === nuevoId);
  if (!nuevo) return;
  const viejo = pasoActual().ej;
  const series = entreno.descarga ? Math.max(1, Math.ceil(nuevo.series / 2)) : nuevo.series;
  const ej = { ...nuevo, series };
  const primero = entreno.pasos.findIndex((p) => p.ej === viejo);
  const resto = entreno.pasos.filter((p) => p.ej !== viejo);
  resto.splice(primero, 0, ...Array.from({ length: series }, (_, i) => ({ ej, serie: i + 1 })));
  entreno.pasos = resto;
  entreno.dia = dia;
  $('#entreno-avance').max = entreno.pasos.length;
  pintarEntreno();
  mostrarHoy();
}

// --------------------------------------------------------------------------- descarga
function fechaLarga(iso) {
  return deISO(iso).toLocaleDateString('es', { weekday: 'long', day: 'numeric', month: 'long' });
}

async function cambiarDescarga(boton, metodo) {
  if (!await conBoton(boton, () => api('/descarga', { metodo }))) return;
  invalidarCargas();
  avisar(metodo === 'POST' ? 'Semana de descarga activada: cargas −10 % y la mitad de series.' : 'Descarga terminada.');
  pintarDescarga();
}

/** Aviso en «Mi rutina»: descarga activa o recomendada. */
async function pintarDescarga() {
  const caja = $('#banner-descarga');
  let datos;
  try { datos = await api('/descarga'); } catch { caja.hidden = true; return; }
  if (!datos.activa && !datos.recomendada) { caja.hidden = true; return; }
  caja.hidden = false;
  caja.className = `banner-descarga ${datos.activa ? 'activa' : 'sugerida'}`;
  const accion = datos.activa
    ? botonAccion('Terminar descarga', 'secundario', (b) => cambiarDescarga(b, 'DELETE'))
    : botonAccion('Activar semana de descarga', 'primario', (b) => cambiarDescarga(b, 'POST'));
  caja.replaceChildren(
    el('div', {},
      el('b', {}, datos.activa ? `Semana de descarga hasta el ${fechaLarga(datos.hasta)}` : `Llevas ${datos.semanas_seguidas} semanas seguidas entrenando`),
      el('p', { class: 'suave' }, datos.activa
        ? 'Cargas −10 % y la mitad de las series: tu cuerpo se recupera para seguir progresando.'
        : 'Una semana de descarga (menos peso y menos series) ayuda a recuperar y a romper estancamientos.')),
    accion);
}
