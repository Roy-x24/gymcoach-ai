'use strict';
/* GymCoach AI – racha, logros y calendario de asistencia (se calculan en el navegador
 * a partir del progreso y de los días de la rutina). Usa utilidades globales de app.js. */

const SEMANAS_CALENDARIO = 12;

// ------------------------------------------------------------------- fechas
const aISO = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
function deISO(texto) {
  const [a, m, d] = texto.split('-').map(Number);
  return new Date(a, m - 1, d);
}
const sumarDias = (fecha, n) => new Date(fecha.getFullYear(), fecha.getMonth(), fecha.getDate() + n);
const nombreDia = (fecha) => DIAS_JS[fecha.getDay()];
/** Lunes de la semana de `fecha`. */
const lunesDe = (fecha) => sumarDias(fecha, -((fecha.getDay() + 6) % 7));
const hoyLocal = () => deISO(hoyISO());

// ---------------------------------------------------------------- estadísticas
/**
 * Racha: días de entreno consecutivos cumplidos. Los días de descanso no la rompen;
 * un día de rutina sin entrenar sí. Hoy, si aún no entrenaste, no cuenta como fallo.
 */
function rachaActual(completados, diasRutina, hoy) {
  let racha = 0;
  let fecha = hoy;
  if (!completados.has(aISO(hoy))) fecha = sumarDias(hoy, -1);
  for (let i = 0; i < 400; i += 1, fecha = sumarDias(fecha, -1)) {
    if (completados.has(aISO(fecha))) racha += 1;
    else if (diasRutina.has(nombreDia(fecha))) break;
  }
  return racha;
}

function mejorRacha(completados, diasRutina, desde, hoy) {
  let mejor = 0;
  let actual = 0;
  for (let fecha = desde; fecha <= hoy; fecha = sumarDias(fecha, 1)) {
    if (completados.has(aISO(fecha))) { actual += 1; mejor = Math.max(mejor, actual); }
    else if (diasRutina.has(nombreDia(fecha)) && aISO(fecha) !== aISO(hoy)) actual = 0;
  }
  return mejor;
}

/** Semanas (lunes–domingo) en las que se cumplieron todos los días de la rutina. */
function semanasPerfectas(completados, diasRutina, desde, hoy) {
  if (!diasRutina.size) return 0;
  let total = 0;
  for (let lunes = lunesDe(desde); lunes <= hoy; lunes = sumarDias(lunes, 7)) {
    const dias = Array.from({ length: 7 }, (_, i) => sumarDias(lunes, i)).filter((d) => diasRutina.has(nombreDia(d)));
    if (dias.every((d) => completados.has(aISO(d)))) total += 1;
  }
  return total;
}

function calcularEstadisticas(registros, diasRutina, objetivo) {
  const hoy = hoyLocal();
  const completados = new Set(registros.filter((r) => r.entrenamiento_completado).map((r) => r.fecha));
  const fechas = registros.map((r) => r.fecha).sort();
  const desde = fechas.length ? deISO(fechas[0]) : hoy;
  // registros vienen del más reciente al más antiguo
  const variacion = registros.length >= 2 ? registros[0].peso_kg - registros[registros.length - 1].peso_kg : 0;
  let avanceObjetivo = 0;
  if (objetivo === 'perder_grasa') avanceObjetivo = Math.max(0, -variacion);
  else if (objetivo === 'ganar_musculo') avanceObjetivo = Math.max(0, variacion);
  else avanceObjetivo = registros.length >= 8 && Math.abs(variacion) <= 1 ? 1 : 0;

  const lunes = lunesDe(hoy);
  const estaSemana = Array.from({ length: 7 }, (_, i) => sumarDias(lunes, i));
  return {
    hoy, completados, desde, avanceObjetivo,
    entrenos: completados.size,
    registros: registros.length,
    racha: rachaActual(completados, diasRutina, hoy),
    mejorRacha: mejorRacha(completados, diasRutina, desde, hoy),
    semanasPerfectas: semanasPerfectas(completados, diasRutina, desde, hoy),
    semanaHechos: estaSemana.filter((d) => completados.has(aISO(d))).length,
    semanaMeta: estaSemana.filter((d) => diasRutina.has(nombreDia(d))).length,
  };
}

// --------------------------------------------------------------------- logros
function definirLogros(objetivo) {
  const meta = {
    perder_grasa: { icono: 'meta', titulo: 'Primer kilo menos', descripcion: 'Baja 1 kg desde tu primer registro.' },
    ganar_musculo: { icono: 'meta', titulo: 'Primer kilo ganado', descripcion: 'Sube 1 kg desde tu primer registro.' },
  }[objetivo] ?? { icono: 'peso', titulo: 'Peso estable', descripcion: 'Mantén tu peso (±1 kg) durante 8 registros.' };
  return [
    { icono: 'bandera', titulo: 'Primer entreno', descripcion: 'Completa tu primer entrenamiento.', meta: 1, valor: (s) => s.entrenos },
    { icono: 'pesa', titulo: 'En marcha', descripcion: 'Completa 5 entrenamientos.', meta: 5, valor: (s) => s.entrenos },
    { icono: 'pesa', titulo: 'Constante', descripcion: 'Completa 10 entrenamientos.', meta: 10, valor: (s) => s.entrenos },
    { icono: 'trofeo', titulo: 'Imparable', descripcion: 'Completa 25 entrenamientos.', meta: 25, valor: (s) => s.entrenos },
    { icono: 'racha', titulo: 'Racha de 3', descripcion: 'Cumple 3 días de entreno seguidos.', meta: 3, valor: (s) => s.mejorRacha },
    { icono: 'rayo', titulo: 'Racha de 7', descripcion: 'Cumple 7 días de entreno seguidos.', meta: 7, valor: (s) => s.mejorRacha },
    { icono: 'calendario', titulo: 'Semana perfecta', descripcion: 'Cumple todos los días de tu rutina en una semana.', meta: 1, valor: (s) => s.semanasPerfectas },
    { icono: 'nota', titulo: 'Diario al día', descripcion: 'Registra 7 días distintos.', meta: 7, valor: (s) => s.registros },
    { ...meta, meta: 1, valor: (s) => s.avanceObjetivo, decimales: true },
  ];
}

function tarjetaLogro(logro, stats) {
  const valor = logro.valor(stats);
  const hecho = valor >= logro.meta;
  const progreso = hecho ? null : el('progress', { max: String(logro.meta), value: String(Math.min(valor, logro.meta)), 'aria-label': logro.titulo });
  const texto = hecho ? 'Conseguido'
    : `${logro.decimales ? Math.min(valor, logro.meta).toFixed(1) : Math.min(valor, logro.meta)} / ${logro.meta}`;
  return el('li', { class: `logro ${hecho ? 'conseguido' : 'bloqueado'}`, title: logro.descripcion },
    el('span', { class: 'logro-icono', 'aria-hidden': 'true' }, icono(logro.icono)),
    el('div', { class: 'logro-texto' },
      el('b', {}, logro.titulo), el('span', {}, logro.descripcion), progreso,
      el('small', {}, texto)));
}

// ------------------------------------------------------------------ calendario
function estadoDia(fecha, stats, porFecha, diasRutina) {
  const iso = aISO(fecha);
  if (fecha > stats.hoy) return ['futuro', 'Próximamente'];
  if (stats.completados.has(iso)) return ['hecho', 'Entrenado'];
  if (fecha < stats.desde) return ['antes', 'Antes de tu primer registro']; // no se cuenta como fallo
  if (porFecha.has(iso)) return ['registro', 'Registro sin entreno'];
  if (diasRutina.has(nombreDia(fecha))) {
    return iso === aISO(stats.hoy) ? ['pendiente-hoy', 'Hoy toca entrenar'] : ['pendiente', 'Tocaba entrenar'];
  }
  return ['descanso', 'Descanso'];
}

function pintarCalendario(stats, porFecha, diasRutina) {
  const inicio = sumarDias(lunesDe(stats.hoy), -7 * (SEMANAS_CALENDARIO - 1));
  const etiquetas = DIAS_SEMANA.map((d, i) => el('span', { class: `cal-dia ${i % 2 ? 'oculto' : ''}`.trim() }, LETRAS_DIA[d]));
  const celdas = Array.from({ length: SEMANAS_CALENDARIO * 7 }, (_, i) => {
    const fecha = sumarDias(inicio, i);
    const [clase, texto] = estadoDia(fecha, stats, porFecha, diasRutina);
    const esHoy = aISO(fecha) === aISO(stats.hoy);
    const titulo = `${etiqueta(nombreDia(fecha))} ${fecha.getDate()}/${fecha.getMonth() + 1}: ${texto}`;
    return el('i', { class: `celda ${clase}${esHoy ? ' es-hoy' : ''}`, title: titulo });
  });
  $('#calendario').replaceChildren(el('div', { class: 'cal-etiquetas' }, etiquetas), el('div', { class: 'cal-rejilla' }, celdas));
}

// --------------------------------------------------------------------- racha
function pintarRacha(stats) {
  const mensaje = stats.racha === 0
    ? (stats.entrenos ? 'Entrena hoy para empezar una nueva racha.' : 'Completa tu primer entreno para empezar.')
    : `¡Sigue así! Tu mejor racha es de ${plural(stats.mejorRacha, 'día', 'días')}.`;
  $('#racha').replaceChildren(
    el('span', { class: `racha-fuego${stats.racha ? ' activa' : ''}`, 'aria-hidden': 'true' }, icono('racha')),
    el('div', {},
      el('b', { class: 'racha-cifra' }, String(stats.racha)),
      el('span', { class: 'racha-rotulo' }, stats.racha === 1 ? 'día de entreno seguido' : 'días de entreno seguidos'),
      el('p', { class: 'suave' }, mensaje),
      stats.semanaMeta
        ? el('p', { class: 'racha-semana' }, 'Esta semana: ', el('b', {}, `${stats.semanaHechos} de ${stats.semanaMeta}`), ' entrenos')
        : ''));
}

// ---------------------------------------------------------------------- todo
async function pintarLogros(registros) {
  let diasRutina = new Set(estado.socio.dias_disponibles);
  try {
    const { dias } = await api('/rutina');
    if (dias.length) diasRutina = new Set(dias.map((d) => d.dia));
  } catch { /* se usan los días del perfil */ }
  const stats = calcularEstadisticas(registros, diasRutina, estado.socio.objetivo);
  const porFecha = new Set(registros.map((r) => r.fecha));
  pintarRacha(stats);
  pintarCalendario(stats, porFecha, diasRutina);
  const logros = definirLogros(estado.socio.objetivo).map((l) => [l, l.valor(stats) >= l.meta]);
  logros.sort((a, b) => Number(b[1]) - Number(a[1])); // conseguidos primero
  $('#lista-logros').replaceChildren(...logros.map(([l]) => tarjetaLogro(l, stats)));
}
