'use strict';
/* GymCoach AI – entreno guiado y fichas de ejercicio.
 * Usa las utilidades globales de app.js (el, svg, api, avisar, etiqueta, volumen…).
 * Todo el texto se inserta como nodos de texto: nunca se inserta HTML. */

// ------------------------------------------------------------------ diálogos
function abrirDialogo(dialogo) {
  if (!dialogo.open) dialogo.showModal();
}

/** Botones [data-cerrar] y clic en el fondo cierran el diálogo (el de entreno pide confirmación). */
function prepararDialogos() {
  for (const dialogo of $$('dialog.dialogo')) {
    for (const boton of $$('[data-cerrar]', dialogo)) {
      boton.addEventListener('click', () => cerrarDialogo(dialogo));
    }
    dialogo.addEventListener('click', (e) => { if (e.target === dialogo) cerrarDialogo(dialogo); });
    dialogo.addEventListener('cancel', (e) => { e.preventDefault(); cerrarDialogo(dialogo); });
  }
  $('#dialogo-entreno').addEventListener('close', detenerTemporizadores);
  $('#dialogo-ficha').addEventListener('close', detenerDemo);
}

function cerrarDialogo(dialogo) {
  if (dialogo.id === 'dialogo-entreno' && entreno.completadas > 0 && entreno.fase !== 'fin'
    && !window.confirm('¿Salir del entreno? Se perderá el avance de esta sesión.')) return;
  dialogo.close();
}

// ------------------------------------------------------------------- fichas
let fichas = null;

async function cargarFichas() {
  if (fichas) return fichas;
  try {
    const respuesta = await fetch('/static/fichas.json', { credentials: 'same-origin' });
    fichas = respuesta.ok ? await respuesta.json() : {};
  } catch { fichas = {}; }
  return fichas;
}

/** Abre la ficha de un ejercicio de la rutina ({nombre, grupo_muscular, series, repeticiones, medida}). */
async function abrirFicha(ejercicio) {
  const ficha = (await cargarFichas())[ejercicio.nombre];
  $('#ficha-titulo').textContent = ejercicio.nombre;
  const grupo = $('#ficha-grupo');
  grupo.textContent = etiqueta(ejercicio.grupo_muscular);
  grupo.className = `grupo g-${ejercicio.grupo_muscular}`;

  const partes = [];
  const demo = crearDemo(ejercicio.nombre);
  if (demo) partes.push(demo);
  if (ficha?.que_es) partes.push(el('div', { class: 'ficha-que-es' }, el('h3', {}, 'Qué es'), el('p', {}, ficha.que_es)));
  if (ejercicio.series) partes.push(el('p', { class: 'ficha-volumen' }, 'En tu rutina: ', el('b', {}, volumen(ejercicio))));
  if (!ficha) {
    partes.push(el('p', { class: 'suave' }, 'Aún no hay ficha para este ejercicio.'));
  } else {
    partes.push(
      el('div', {}, el('h3', {}, 'Músculos que trabaja'),
        el('div', { class: 'pastillas' }, ficha.musculos.map((m) => el('span', { class: 'pastilla' }, m)))),
      el('div', {}, el('h3', {}, 'Cómo se hace'), el('ol', { class: 'ficha-pasos' }, ficha.pasos.map((p) => el('li', {}, p)))),
      el('div', { class: 'ficha-consejos' }, el('h3', {}, 'Consejos de técnica'), el('ul', {}, ficha.consejos.map((c) => el('li', {}, c)))),
    );
  }
  partes.push(el('p', { class: 'nota' }, 'Si sientes dolor, detente y consulta a un profesional.'));
  $('#ficha-cuerpo').replaceChildren(...partes);
  abrirDialogo($('#dialogo-ficha'));
}

/** Nombre de ejercicio pulsable que abre su ficha. */
function botonEjercicio(ejercicio, clase = 'ejercicio-nombre') {
  const boton = el('button', { type: 'button', class: `${clase} enlace-ficha`, title: 'Ver cómo se hace' }, ejercicio.nombre);
  boton.addEventListener('click', () => abrirFicha(ejercicio));
  return boton;
}

// ----------------------------------------------------------- entreno guiado
const DESCANSO_INICIAL = 60;
const entreno = {
  dia: null, pasos: [], indice: 0, completadas: 0, fase: 'trabajo',
  inicio: 0, restante: 0, descanso: DESCANSO_INICIAL, cuentaSerie: false, peso: null,
  reloj: null, cuenta: null,
};

const dosCifras = (n) => String(n).padStart(2, '0');
const formatoTiempo = (s) => `${dosCifras(Math.floor(s / 60))}:${dosCifras(s % 60)}`;

function detenerTemporizadores() {
  clearInterval(entreno.reloj);
  clearInterval(entreno.cuenta);
  entreno.reloj = null;
  entreno.cuenta = null;
}

/** Pitido corto al terminar un descanso o una serie por tiempo (sin archivos de audio). */
function pitido() {
  try {
    const Contexto = window.AudioContext || window.webkitAudioContext;
    const ctx = new Contexto();
    const osc = ctx.createOscillator();
    const vol = ctx.createGain();
    osc.frequency.value = 880;
    vol.gain.setValueAtTime(0.15, ctx.currentTime);
    vol.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.35);
    osc.connect(vol).connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.35);
    navigator.vibrate?.(200);
  } catch { /* sin audio: no pasa nada */ }
}

async function iniciarEntreno(dia) {
  if (!dia?.ejercicios?.length) return;
  detenerTemporizadores();
  Object.assign(entreno, {
    dia, indice: 0, completadas: 0, fase: 'trabajo', inicio: Date.now(), descanso: DESCANSO_INICIAL, cuentaSerie: false,
    pasos: dia.ejercicios.flatMap((ej) => Array.from({ length: ej.series }, (_, i) => ({ ej, serie: i + 1 }))),
  });
  entreno.peso = estado.socio.peso_kg;
  try { // último peso registrado para proponerlo al final
    const { registros } = await api('/progreso?limite=1');
    if (registros[0]) entreno.peso = registros[0].peso_kg;
  } catch { /* se usa el del perfil */ }
  $('#entreno-dia').textContent = `Entreno · ${etiqueta(dia.dia)}`;
  $('#entreno-avance').max = entreno.pasos.length;
  entreno.reloj = setInterval(() => {
    $('#entreno-reloj').textContent = formatoTiempo(Math.floor((Date.now() - entreno.inicio) / 1000));
  }, 1000);
  $('#entreno-reloj').textContent = '00:00';
  pintarEntreno();
  abrirDialogo($('#dialogo-entreno'));
}

const pasoActual = () => entreno.pasos[entreno.indice];

function textoSiguiente() {
  const siguiente = entreno.pasos[entreno.indice + (entreno.fase === 'descanso' ? 0 : 1)];
  if (!siguiente) return 'Es la última serie. ¡Vamos!';
  return `Después: ${siguiente.ej.nombre} · serie ${siguiente.serie} de ${siguiente.ej.series}`;
}

function botonAccionEntreno(texto, tipo, accion, extra = {}) {
  const boton = el('button', { type: 'button', class: `boton ${tipo}`, ...extra }, texto);
  boton.addEventListener('click', accion);
  return boton;
}

function pintarEntreno() {
  $('#entreno-avance').value = entreno.completadas;
  if (entreno.fase === 'descanso') return pintarDescanso();
  if (entreno.fase === 'fin') return pintarFin();
  return pintarTrabajo();
}

function pintarTrabajo() {
  const { ej, serie } = pasoActual();
  const porTiempo = ej.medida === 'segundos';
  const objetivo = el('div', { class: 'entreno-objetivo' },
    el('b', { id: 'entreno-cifra' }, porTiempo ? `${ej.repeticiones} s` : String(ej.repeticiones)),
    el('span', {}, porTiempo ? 'de trabajo' : 'repeticiones'));

  const acciones = porTiempo && !entreno.cuentaSerie
    ? [botonAccionEntreno(`Iniciar ${ej.repeticiones} s`, 'primario grande', () => iniciarSeriePorTiempo(ej.repeticiones))]
    : [botonAccionEntreno('✓ Serie hecha', 'primario grande', serieHecha)];
  acciones.push(botonAccionEntreno('Saltar ejercicio', 'secundario', saltarEjercicio));

  $('#entreno-cuerpo').replaceChildren(
    el('div', { class: `entreno-ejercicio g-${ej.grupo_muscular}` },
      el('span', { class: `grupo g-${ej.grupo_muscular}` }, etiqueta(ej.grupo_muscular)),
      botonEjercicio(ej, 'entreno-nombre'),
      el('p', { class: 'entreno-serie' }, `Serie ${serie} de ${ej.series}`),
      el('div', { class: 'entreno-puntos', 'aria-hidden': 'true' },
        Array.from({ length: ej.series }, (_, i) => el('i', { class: i < serie - 1 ? 'hecho' : (i === serie - 1 ? 'actual' : '') }))),
      objetivo),
    el('div', { class: 'entreno-acciones' }, acciones),
    el('p', { class: 'entreno-siguiente' }, textoSiguiente()));
}

function iniciarSeriePorTiempo(segundos) {
  entreno.cuentaSerie = true;
  pintarTrabajo();
  let restante = segundos;
  clearInterval(entreno.cuenta);
  entreno.cuenta = setInterval(() => {
    restante -= 1;
    const cifra = $('#entreno-cifra');
    if (cifra) cifra.textContent = `${Math.max(restante, 0)} s`;
    if (restante <= 0) { clearInterval(entreno.cuenta); pitido(); serieHecha(); }
  }, 1000);
}

function serieHecha() {
  clearInterval(entreno.cuenta);
  entreno.cuentaSerie = false;
  entreno.completadas += 1;
  entreno.indice += 1;
  if (entreno.indice >= entreno.pasos.length) { entreno.fase = 'fin'; return pintarEntreno(); }
  return empezarDescanso();
}

function saltarEjercicio() {
  clearInterval(entreno.cuenta);
  entreno.cuentaSerie = false;
  const actual = pasoActual().ej;
  while (entreno.indice < entreno.pasos.length && entreno.pasos[entreno.indice].ej === actual) entreno.indice += 1;
  entreno.fase = entreno.indice >= entreno.pasos.length ? 'fin' : 'trabajo';
  pintarEntreno();
}

function empezarDescanso() {
  entreno.fase = 'descanso';
  entreno.restante = entreno.descanso;
  pintarEntreno();
  clearInterval(entreno.cuenta);
  entreno.cuenta = setInterval(() => {
    entreno.restante -= 1;
    if (entreno.restante <= 0) { pitido(); terminarDescanso(); return; }
    actualizarAnillo();
  }, 1000);
}

function terminarDescanso() {
  clearInterval(entreno.cuenta);
  entreno.fase = 'trabajo';
  pintarEntreno();
}

function ajustarDescanso(delta) {
  entreno.restante = Math.max(5, entreno.restante + delta);
  entreno.descanso = Math.max(15, entreno.descanso + delta); // se recuerda para los siguientes descansos
  actualizarAnillo();
}

const RADIO_ANILLO = 54;
const CIRCUNFERENCIA = 2 * Math.PI * RADIO_ANILLO;

function actualizarAnillo() {
  const cifra = $('#descanso-cifra');
  const arco = $('#descanso-arco');
  if (!cifra || !arco) return;
  cifra.textContent = formatoTiempo(entreno.restante);
  const fraccion = Math.min(entreno.restante / Math.max(entreno.descanso, entreno.restante), 1);
  arco.setAttribute('stroke-dashoffset', String(CIRCUNFERENCIA * (1 - fraccion)));
}

function pintarDescanso() {
  const anillo = svg('svg', { viewBox: '0 0 120 120', class: 'anillo', 'aria-hidden': 'true' });
  anillo.append(
    svg('circle', { class: 'anillo-fondo', cx: '60', cy: '60', r: String(RADIO_ANILLO) }),
    svg('circle', {
      id: 'descanso-arco', class: 'anillo-arco', cx: '60', cy: '60', r: String(RADIO_ANILLO),
      'stroke-dasharray': String(CIRCUNFERENCIA), 'stroke-dashoffset': '0', transform: 'rotate(-90 60 60)',
    }));
  $('#entreno-cuerpo').replaceChildren(
    el('div', { class: 'entreno-descanso' },
      el('span', { class: 'hoy-etiqueta' }, 'Descanso'),
      el('div', { class: 'anillo-envoltorio' }, anillo,
        el('b', { id: 'descanso-cifra', class: 'anillo-cifra', 'aria-live': 'off' }, formatoTiempo(entreno.restante))),
      el('div', { class: 'entreno-acciones compactas' },
        botonAccionEntreno('−15 s', 'secundario', () => ajustarDescanso(-15), { 'aria-label': 'Quitar 15 segundos' }),
        botonAccionEntreno('Saltar descanso', 'primario', terminarDescanso),
        botonAccionEntreno('+15 s', 'secundario', () => ajustarDescanso(15), { 'aria-label': 'Añadir 15 segundos' }))),
    el('p', { class: 'entreno-siguiente' }, textoSiguiente()));
  actualizarAnillo();
}

function pintarFin() {
  detenerTemporizadores();
  const minutos = Math.max(1, Math.round((Date.now() - entreno.inicio) / 60000));
  const total = entreno.pasos.length;
  const ejercicios = new Set(entreno.pasos.slice(0, entreno.indice).map((p) => p.ej.nombre)).size;
  const notas = `Entreno guiado (${etiqueta(entreno.dia.dia)}): ${entreno.completadas} de ${total} series en ${minutos} min.`;
  const dato = (valor, rotulo) => el('div', {}, el('b', {}, valor), el('span', {}, rotulo));

  const peso = el('input', { id: 'fin-peso', type: 'number', min: '30', max: '300', step: '0.1', required: true, value: String(entreno.peso) });
  const nota = el('textarea', { id: 'fin-notas', rows: '2', maxlength: '500' });
  nota.value = notas;
  const guardar = botonAccionEntreno('Guardar entreno', 'primario grande', () => guardarEntreno(guardar));

  $('#entreno-cuerpo').replaceChildren(
    el('div', { class: 'entreno-fin' },
      el('span', { class: 'entreno-trofeo', 'aria-hidden': 'true' }, entreno.completadas === total ? '🏆' : '💪'),
      el('h3', {}, entreno.completadas === total ? '¡Entreno completado!' : '¡Buen trabajo!'),
      el('div', { class: 'semana-datos entreno-resumen' },
        dato(`${entreno.completadas}/${total}`, 'series'), dato(String(ejercicios), 'ejercicios'), dato(`${minutos} min`, 'duración')),
      el('label', { class: 'campo' }, el('span', {}, 'Tu peso de hoy (kg)'), peso),
      el('label', { class: 'campo' }, el('span', {}, 'Notas'), nota)),
    el('div', { class: 'entreno-acciones' }, guardar,
      botonAccionEntreno('Salir sin guardar', 'secundario', () => $('#dialogo-entreno').close())));
}

async function guardarEntreno(boton) {
  const cuerpo = {
    fecha: hoyISO(), peso_kg: Number($('#fin-peso').value),
    entrenamiento_completado: entreno.completadas > 0,
  };
  const notas = $('#fin-notas').value.trim();
  if (notas) cuerpo.notas = notas;
  const guardado = await conBoton(boton, () => api('/progreso', { metodo: 'POST', cuerpo }));
  if (!guardado) return;
  $('#dialogo-entreno').close();
  avisar('¡Entreno guardado en tu progreso!');
  mostrarHoy();
  if (!$('#panel-progreso').hidden) cargarProgreso();
}

document.addEventListener('DOMContentLoaded', prepararDialogos);
