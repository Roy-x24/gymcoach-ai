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
  const progresion = await progresionDe(ejercicio.nombre);
  if (progresion?.sesiones.length) {
    partes.push(el('p', { class: 'ficha-volumen' }, 'Tu récord: ', el('b', {}, textoRecord(progresion)),
      el('span', { class: 'suave' }, ` · ${progresion.sugerencia.texto}`)));
  }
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
  registro: [], cargas: {}, ultimas: {}, descarga: false, extras: null,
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
    pasos: [], registro: [], ultimas: {}, cargas: {}, descarga: false, extras: null,
  });
  entreno.peso = estado.socio.peso_kg;
  try { entreno.descarga = (await api('/descarga')).activa; } catch { /* sin descarga */ }
  // En semana de descarga se hace la mitad de las series de cada ejercicio.
  entreno.pasos = dia.ejercicios.flatMap((original) => {
    const ej = entreno.descarga ? { ...original, series: Math.max(1, Math.ceil(original.series / 2)) } : original;
    return Array.from({ length: ej.series }, (_, i) => ({ ej, serie: i + 1 }));
  });
  entreno.extras = await extrasDelDia(dia);
  entreno.fase = entreno.extras.calentamiento.length ? 'calentamiento' : 'trabajo';
  try { // sugerencias de carga (sobrecarga progresiva) de cada ejercicio de hoy
    for (const p of await cargarCargas(true)) entreno.cargas[p.ejercicio_id] = p;
  } catch { /* sin sugerencias: se anota igual */ }
  try { // último peso registrado para proponerlo al final
    const { registros } = await api('/progreso?limite=1');
    if (registros[0]) entreno.peso = registros[0].peso_kg;
  } catch { /* se usa el del perfil */ }
  $('#entreno-dia').textContent = `Entreno · ${etiqueta(dia.dia)}${entreno.descarga ? ' · Descarga' : ''}`;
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
  if (entreno.fase === 'calentamiento' || entreno.fase === 'estiramiento') {
    return pintarExtras(entreno.fase === 'calentamiento' ? 'calentamiento' : 'estiramientos');
  }
  if (entreno.fase === 'fin') return pintarFin();
  return pintarTrabajo();
}

const PASO_CARGA = { mancuernas: 1, kettlebell: 2 };

/** Campo numérico con botones − / + (cómodo con una mano en el gimnasio). */
function campoContador(id, rotulo, valor, { paso, min, max }) {
  const campo = el('input', { id, type: 'number', inputmode: 'decimal', min: String(min), max: String(max), step: '0.5', value: String(valor) });
  const mover = (signo) => {
    const actual = Number(campo.value) || 0;
    campo.value = String(Math.min(max, Math.max(min, Math.round((actual + signo * paso) * 100) / 100)));
  };
  const boton = (texto, signo, etiquetaAria) => {
    const b = el('button', { type: 'button', class: 'contador-boton', 'aria-label': etiquetaAria }, texto);
    b.addEventListener('click', () => mover(signo));
    return b;
  };
  return el('label', { class: 'contador' }, el('span', {}, rotulo),
    el('div', { class: 'contador-cuerpo' }, boton('−', -1, `Menos ${rotulo}`), campo, boton('+', 1, `Más ${rotulo}`)));
}

/** Sugerencia de carga y campos para anotar la serie (no aplica a ejercicios por tiempo). */
function bloqueSerie(ej, progresion) {
  const sugerencia = progresion?.sugerencia;
  const aviso = sugerencia
    ? el('p', { class: `sugerencia sug-${sugerencia.accion}` },
      icono(ICONO_SUGERENCIA[sugerencia.accion]), ` ${sugerencia.texto}`) : null;
  if (ej.medida === 'segundos') return aviso ? [aviso] : [];
  const campos = [];
  if (llevaCarga(ej.equipo)) {
    const ultima = progresion?.sesiones.at(-1)?.carga_max;
    const inicial = entreno.ultimas[ej.ejercicio_id] ?? sugerencia?.carga_kg ?? ultima ?? '';
    campos.push(campoContador('serie-carga', ej.equipo === 'mancuernas' ? 'Kg por mancuerna' : 'Carga (kg)', inicial,
      { paso: PASO_CARGA[ej.equipo] ?? 2.5, min: 0, max: 500 }));
  }
  campos.push(campoContador('serie-reps', 'Repeticiones', ej.repeticiones, { paso: 1, min: 1, max: 600 }));
  return [aviso, el('div', { class: 'serie-campos' }, campos)];
}

/** Guarda la serie que se acaba de terminar con lo que escribió el socio. */
function anotarSerie() {
  const paso = pasoActual();
  if (!paso) return;
  const { ej, serie } = paso;
  let repeticiones = ej.repeticiones;
  let carga = null;
  if (ej.medida !== 'segundos') {
    const reps = Number($('#serie-reps')?.value);
    if (Number.isInteger(reps) && reps >= 1 && reps <= 600) repeticiones = reps;
    const valor = $('#serie-carga')?.value;
    if (valor !== undefined && valor !== '' && Number(valor) > 0 && Number(valor) <= 500) {
      carga = Number(valor);
      entreno.ultimas[ej.ejercicio_id] = carga; // la siguiente serie propone la misma carga
    }
  }
  const registro = { ejercicio_id: ej.ejercicio_id, serie, repeticiones };
  if (carga) registro.carga_kg = carga;
  entreno.registro = entreno.registro.filter((r) => !(r.ejercicio_id === ej.ejercicio_id && r.serie === serie));
  entreno.registro.push(registro);
}

function pintarTrabajo() {
  const { ej, serie } = pasoActual();
  const porTiempo = ej.medida === 'segundos';
  const objetivo = el('div', { class: 'entreno-objetivo' },
    el('b', { id: 'entreno-cifra' }, porTiempo ? `${ej.repeticiones} s` : String(ej.repeticiones)),
    el('span', {}, porTiempo ? 'de trabajo' : 'repeticiones'));

  const acciones = porTiempo && !entreno.cuentaSerie
    ? [botonAccionEntreno(`Iniciar ${ej.repeticiones} s`, 'primario grande', () => iniciarSeriePorTiempo(ej.repeticiones))]
    : [botonAccionEntreno([icono('hecho'), 'Serie hecha'], 'primario grande', serieHecha)];
  if (serie === 1 && !entreno.cuentaSerie) {
    acciones.push(botonAccionEntreno([icono('cambiar'), 'Cambiar ejercicio'], 'secundario', () => abrirCambio(entreno.dia.dia, ej, alCambiarEnEntreno)));
  }
  acciones.push(botonAccionEntreno('Saltar ejercicio', 'secundario', saltarEjercicio));

  $('#entreno-cuerpo').replaceChildren(
    el('div', { class: `entreno-ejercicio g-${ej.grupo_muscular}` },
      el('span', { class: `grupo g-${ej.grupo_muscular}` }, etiqueta(ej.grupo_muscular)),
      botonEjercicio(ej, 'entreno-nombre'),
      el('p', { class: 'entreno-serie' }, `Serie ${serie} de ${ej.series}`),
      el('div', { class: 'entreno-puntos', 'aria-hidden': 'true' },
        Array.from({ length: ej.series }, (_, i) => el('i', { class: i < serie - 1 ? 'hecho' : (i === serie - 1 ? 'actual' : '') }))),
      objetivo, ...bloqueSerie(ej, entreno.cargas[ej.ejercicio_id])),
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
  anotarSerie();
  entreno.cuentaSerie = false;
  entreno.completadas += 1;
  entreno.indice += 1;
  if (entreno.indice >= entreno.pasos.length) return finDeSeries();
  return empezarDescanso();
}

function saltarEjercicio() {
  clearInterval(entreno.cuenta);
  entreno.cuentaSerie = false;
  const actual = pasoActual().ej;
  while (entreno.indice < entreno.pasos.length && entreno.pasos[entreno.indice].ej === actual) entreno.indice += 1;
  if (entreno.indice >= entreno.pasos.length) return finDeSeries();
  entreno.fase = 'trabajo';
  return pintarEntreno();
}

function comenzarSeries() {
  entreno.fase = 'trabajo';
  pintarEntreno();
}

/** Tras la última serie: estiramientos (si hay) y después el resumen. */
function finDeSeries() {
  entreno.fase = entreno.extras?.estiramientos.length ? 'estiramiento' : 'fin';
  pintarEntreno();
}

function terminarEntreno() {
  entreno.fase = 'fin';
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
      el('span', { class: 'entreno-trofeo', 'aria-hidden': 'true' }, icono(entreno.completadas === total ? 'trofeo' : 'hecho')),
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
  const guardado = await conBoton(boton, async () => {
    let series = null;
    if (entreno.registro.length) {
      series = await api('/series', { metodo: 'POST', cuerpo: { fecha: cuerpo.fecha, series: entreno.registro } });
    }
    await api('/progreso', { metodo: 'POST', cuerpo });
    return series ?? { records_nuevos: [] };
  });
  if (!guardado) return;
  invalidarCargas();
  $('#dialogo-entreno').close();
  const records = guardado.records_nuevos.map((r) => r.texto);
  avisar(records.length ? `¡Nuevo récord! ${records.join(' · ')}` : '¡Entreno guardado en tu progreso!');
  mostrarHoy();
  if (!$('#panel-progreso').hidden) cargarProgreso();
}

document.addEventListener('DOMContentLoaded', prepararDialogos);
