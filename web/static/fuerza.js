'use strict';
/* GymCoach AI – fuerza y récords: historial de cargas por ejercicio, récords personales y
 * sobrecarga progresiva (la sugerencia la calcula el servidor). Usa utilidades de app.js. */

let cargasCache = null;

/** Progresión de todos los ejercicios (se pide una vez; `forzar` la refresca). */
async function cargarCargas(forzar = false) {
  if (forzar || !cargasCache) cargasCache = (await api('/cargas')).ejercicios;
  return cargasCache;
}

const invalidarCargas = () => { cargasCache = null; };
const kilos = (valor) => String(Math.round(valor * 100) / 100).replace('.', ',');
const EQUIPOS_CON_CARGA = ['barra', 'maquina', 'polea', 'mancuernas', 'kettlebell'];
const llevaCarga = (equipo) => EQUIPOS_CON_CARGA.includes(equipo);

/** Progresión de un ejercicio por nombre (para la ficha y el entreno). */
async function progresionDe(nombre) {
  try { return (await cargarCargas()).find((p) => p.nombre === nombre) ?? null; } catch { return null; }
}

function textoRecord(p) {
  const r = p.records;
  if (r.carga) return `${kilos(r.carga.valor)} kg × ${r.carga.repeticiones}`;
  if (r.repeticiones) return `${r.repeticiones.valor} ${p.medida === 'segundos' ? 's' : 'reps'}`;
  return '—';
}

/** Curva pequeña de la evolución (carga máxima o repeticiones por sesión). */
function minigrafico(valores) {
  const ancho = 120, alto = 38, margen = 4;
  const minimo = Math.min(...valores), maximo = Math.max(...valores);
  const rango = maximo - minimo || 1;
  const x = (i) => margen + (i * (ancho - 2 * margen)) / (valores.length - 1);
  const y = (v) => alto - margen - ((v - minimo) * (alto - 2 * margen)) / rango;
  const dibujo = svg('svg', { viewBox: `0 0 ${ancho} ${alto}`, class: 'minigrafico', 'aria-hidden': 'true' });
  dibujo.append(
    svg('polyline', { class: 'linea', points: valores.map((v, i) => `${x(i)},${y(v)}`).join(' ') }),
    svg('circle', { class: 'punto', cx: x(valores.length - 1), cy: y(valores[valores.length - 1]), r: 3 }));
  return dibujo;
}

const ICONO_SUGERENCIA = { subir: '▲', mantener: '●', bajar: '▼', empezar: '★' };

function filaFuerza(p) {
  const valores = p.sesiones.map((s) => s.carga_max ?? s.repeticiones_max);
  const primera = valores[0], ultima = valores[valores.length - 1];
  const unidad = p.records.carga ? 'kg' : (p.medida === 'segundos' ? 's' : 'reps');
  const delta = valores.length > 1 && ultima !== primera
    ? `${ultima > primera ? '+' : '−'}${kilos(Math.abs(ultima - primera))} ${unidad} desde el inicio` : null;
  const ejercicio = {
    nombre: p.nombre, grupo_muscular: p.grupo_muscular, medida: p.medida,
    series: p.objetivo_series, repeticiones: p.objetivo_repeticiones,
  };
  return el('article', { class: `fuerza-fila g-${p.grupo_muscular}` },
    el('div', { class: 'fuerza-info' },
      botonEjercicio(ejercicio, 'fuerza-nombre'),
      el('span', { class: 'fuerza-meta' }, `${plural(p.sesiones.length, 'sesión', 'sesiones')}${delta ? ` · ${delta}` : ''}`)),
    valores.length > 1 ? minigrafico(valores) : el('span', { class: 'minigrafico vacio-grafico' }, 'Falta 1 sesión más'),
    el('div', { class: 'fuerza-record' }, el('span', {}, '🏆 Récord'), el('b', {}, textoRecord(p)),
      p.records.e1rm ? el('small', {}, `1RM estimado ${kilos(p.records.e1rm.valor)} kg`) : null),
    el('p', { class: `sugerencia sug-${p.sugerencia.accion}` },
      el('span', { 'aria-hidden': 'true' }, ICONO_SUGERENCIA[p.sugerencia.accion]), ` ${p.sugerencia.texto}`));
}

async function pintarFuerza() {
  const contenedor = $('#fuerza-lista');
  let progresion;
  try { progresion = await cargarCargas(true); } catch { contenedor.replaceChildren(); return; }
  const registrados = progresion.filter((p) => p.sesiones.length);
  if (!registrados.length) {
    contenedor.replaceChildren(el('div', { class: 'vacio compacto' },
      el('p', {}, 'Todavía no hay cargas. Inicia un entreno guiado y anota el peso y las repeticiones de cada serie: '
        + 'aquí verás tus récords y cuándo subir de peso.')));
    return;
  }
  contenedor.replaceChildren(...registrados.map(filaFuerza));
}
