'use strict';
/* GymCoach AI – panel de entrenador (solo lectura). Autónomo: no comparte código con app.js.
 * Todo texto externo se inserta como nodo de texto; nunca se inserta HTML (ver CSP). */

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

function el(etiqueta, atributos = {}, ...hijos) {
  const nodo = document.createElement(etiqueta);
  for (const [k, v] of Object.entries(atributos)) {
    if (v === false || v == null) continue;
    if (k === 'class') nodo.className = v; else nodo.setAttribute(k, v === true ? '' : v);
  }
  for (const h of hijos.flat()) { if (h == null || h === false) continue; nodo.append(h instanceof Node ? h : String(h)); }
  return nodo;
}
const SVG = 'http://www.w3.org/2000/svg';
function svg(etiqueta, atributos = {}, texto) {
  const nodo = document.createElementNS(SVG, etiqueta);
  for (const [k, v] of Object.entries(atributos)) nodo.setAttribute(k, v);
  if (texto !== undefined) nodo.textContent = texto;
  return nodo;
}

const ETIQUETAS = { activo: 'Activo', en_riesgo: 'En riesgo', inactivo: 'Inactivo', nuevo: 'Sin entrenos', miercoles: 'Miércoles', sabado: 'Sábado',
  perder_grasa: 'Perder grasa', ganar_musculo: 'Ganar músculo' };
const etiqueta = (v) => ETIQUETAS[v] ?? (String(v).charAt(0).toUpperCase() + String(v).slice(1).replace(/_/g, ' '));
const DIAS = ['lunes', 'martes', 'miercoles', 'jueves', 'viernes', 'sabado', 'domingo'];
const estado = { socios: [], filtro: 'todos' };
let temporizador = null;

function avisar(mensaje, error = false) {
  const aviso = $('#aviso');
  aviso.textContent = mensaje;
  aviso.className = error ? 'aviso error' : 'aviso';
  aviso.hidden = false;
  clearTimeout(temporizador);
  temporizador = setTimeout(() => { aviso.hidden = true; }, 5000);
}

async function api(ruta, { metodo = 'GET', cuerpo } = {}) {
  const cabeceras = { 'X-Requested-With': 'gymcoach' };
  if (cuerpo !== undefined) cabeceras['Content-Type'] = 'application/json';
  const r = await fetch(`/api/admin${ruta}`, { method: metodo, credentials: 'same-origin', headers: cabeceras, body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo) });
  let datos = null;
  try { datos = await r.json(); } catch { /* sin cuerpo */ }
  if (!r.ok) { const e = new Error(datos?.detail ?? 'No se pudo completar la acción.'); e.estado = r.status; throw e; }
  return datos;
}

// ---------------------------------------------------------------------- gráficos
function barras(contenedor, datos, { ancho = 520, alto = 170 } = {}) {
  const maximo = Math.max(1, ...datos.map((d) => d.valor));
  const margen = { abajo: 22, arriba: 16 };
  const paso = ancho / datos.length;
  const dibujo = svg('svg', { viewBox: `0 0 ${ancho} ${alto}`, 'aria-hidden': 'true' });
  datos.forEach((d, i) => {
    const h = ((alto - margen.abajo - margen.arriba) * d.valor) / maximo;
    const x = i * paso + paso * 0.18;
    dibujo.append(
      svg('rect', { class: 'barra-dato', x, y: alto - margen.abajo - h, width: paso * 0.64, height: Math.max(h, 1), rx: 4 }),
      svg('text', { x: x + paso * 0.32, y: alto - margen.abajo - h - 4, 'text-anchor': 'middle' }, String(d.valor)),
      svg('text', { x: x + paso * 0.32, y: alto - 6, 'text-anchor': 'middle' }, d.rotulo));
  });
  contenedor.replaceChildren(dibujo);
}

// ------------------------------------------------------------------------ vistas
function kpi(valor, rotulo, tono = '') {
  return el('article', { class: `estadistica ${tono}` }, el('div', {}, el('b', {}, valor), el('span', {}, rotulo)));
}

function pintarResumen(r) {
  $('#admin-kpis').replaceChildren(
    kpi(r.total, 'Socios'), kpi(r.activos, 'Activos esta semana', 'bien'),
    kpi(r.en_riesgo, 'En riesgo (8–14 días)', r.en_riesgo ? 'alerta' : ''),
    kpi(r.inactivos, 'Inactivos (+14 días)', r.inactivos ? 'alerta' : ''),
    kpi(r.adherencia_media === null ? '—' : `${r.adherencia_media} %`, 'Adherencia media'));
  barras($('#admin-dias'), DIAS.map((d) => ({ rotulo: etiqueta(d).slice(0, 3), valor: r.entrenos_por_dia[d] ?? 0 })));
  barras($('#admin-semanas'), r.entrenos_por_semana.map((s) => ({ rotulo: s.semana.slice(5), valor: s.entrenos })));
}

function pastilla(estadoSocio) {
  return el('span', { class: `estado estado-${estadoSocio}` }, etiqueta(estadoSocio));
}

function pintarTabla() {
  const filas = estado.socios.filter((s) => estado.filtro === 'todos' || s.estado === estado.filtro);
  $('#admin-vacio').hidden = filas.length > 0;
  $('#admin-tabla').hidden = filas.length === 0;
  $('#admin-tabla tbody').replaceChildren(...filas.map((s) => {
    const fila = el('tr', { class: 'fila-socio', tabindex: '0' },
      el('td', {}, el('b', {}, s.nombre), el('small', { class: 'sub' }, `#${s.id} · ${etiqueta(s.nivel)} · ${etiqueta(s.objetivo)}`)),
      el('td', {}, pastilla(s.estado)),
      el('td', {}, s.ultimo_entreno ? `${s.ultimo_entreno} (hace ${s.dias_sin_entrenar} d)` : '—'),
      el('td', {}, String(s.entrenos_7d)),
      el('td', {}, s.adherencia_pct === null ? '—' : `${s.adherencia_pct} %`),
      el('td', {}, `${s.racha} ${s.racha === 1 ? 'día' : 'días'}`),
      el('td', {}, `${s.peso_kg.toFixed(1)} kg${s.variacion_peso_kg ? ` (${s.variacion_peso_kg > 0 ? '+' : ''}${s.variacion_peso_kg})` : ''}`));
    const abrir = () => abrirDetalle(s.id);
    fila.addEventListener('click', abrir);
    fila.addEventListener('keydown', (e) => { if (e.key === 'Enter') abrir(); });
    return fila;
  }));
  $('#admin-filtros').replaceChildren(...['todos', 'activo', 'en_riesgo', 'inactivo', 'nuevo'].map((f) => {
    const cuantos = f === 'todos' ? estado.socios.length : estado.socios.filter((s) => s.estado === f).length;
    const boton = el('button', { type: 'button', 'aria-pressed': String(f === estado.filtro) }, `${f === 'todos' ? 'Todos' : etiqueta(f)} (${cuantos})`);
    boton.addEventListener('click', () => { estado.filtro = f; pintarTabla(); });
    return boton;
  }));
}

async function abrirDetalle(id) {
  let d;
  try { d = await api(`/socios/${id}`); } catch (e) { avisar(e.message, true); return; }
  const p = d.perfil;
  $('#detalle-titulo').textContent = p.nombre;
  $('#detalle-sub').textContent = `${p.edad} años · ${p.altura_cm} cm · ${etiqueta(p.nivel)} · ${etiqueta(p.objetivo)}`;
  const f = d.fila;
  $('#detalle-cuerpo').replaceChildren(
    el('div', { class: 'detalle-datos' }, pastilla(f.estado),
      el('span', {}, `Adherencia: ${f.adherencia_pct === null ? '—' : `${f.adherencia_pct} %`}`), el('span', {}, `Racha: ${f.racha}`),
      el('span', {}, `Telegram: ${f.telegram ? 'vinculado' : 'no'}`)),
    el('h4', {}, 'Rutina'),
    d.rutina.length ? el('ul', { class: 'detalle-rutina' }, d.rutina.map((dia) => el('li', {}, el('b', {}, etiqueta(dia.dia)),
      ` ${dia.ejercicios.map((e) => e.nombre).join(', ')}`))) : el('p', { class: 'suave' }, 'Aún no tiene rutina.'),
    el('h4', {}, 'Récords'),
    d.records.length ? el('ul', { class: 'detalle-rutina' }, d.records.map((r) => el('li', {}, el('b', {}, r.nombre),
      ` ${r.record.repeticiones ? `${r.record.valor} kg × ${r.record.repeticiones}` : `${r.record.valor}`}`))) : el('p', { class: 'suave' }, 'Sin cargas registradas.'),
    el('h4', {}, 'Últimos registros'),
    d.registros.length ? el('div', { class: 'tabla-envoltorio' }, el('table', {},
      el('thead', {}, el('tr', {}, el('th', {}, 'Fecha'), el('th', {}, 'Peso'), el('th', {}, 'Entreno'))),
      el('tbody', {}, d.registros.slice(0, 10).map((r) => el('tr', {}, el('td', {}, r.fecha), el('td', {}, `${r.peso_kg.toFixed(1)} kg`),
        el('td', {}, r.entrenamiento_completado ? '✓' : '—')))))) : el('p', { class: 'suave' }, 'Sin registros.'));
  const dialogo = $('#admin-detalle');
  if (!dialogo.open) dialogo.showModal();
}

async function cargar() {
  try {
    const [resumen, { socios }] = await Promise.all([api('/resumen'), api('/socios')]);
    estado.socios = socios;
    pintarResumen(resumen);
    pintarTabla();
  } catch (e) { if (e.estado === 401) mostrarAcceso(); else avisar(e.message, true); }
}

function mostrarAcceso(mensaje) {
  $('#admin-vista').hidden = true;
  $('#admin-acceso').hidden = false;
  if (mensaje) $('#admin-mensaje').textContent = mensaje;
}

async function iniciar() {
  for (const d of $$('dialog')) {
    for (const b of $$('[data-cerrar]', d)) b.addEventListener('click', () => d.close());
    d.addEventListener('click', (e) => { if (e.target === d) d.close(); });
  }
  $('#form-admin').addEventListener('submit', async (e) => {
    e.preventDefault();
    const boton = $('#form-admin button');
    boton.disabled = true;
    try {
      await api('/entrar', { metodo: 'POST', cuerpo: { clave: $('#admin-clave').value } });
      $('#admin-clave').value = '';
      $('#admin-acceso').hidden = true;
      $('#admin-vista').hidden = false;
      cargar();
    } catch (error) { avisar(error.message, true); } finally { boton.disabled = false; }
  });
  $('#admin-salir').addEventListener('click', async () => { try { await api('/salir', { metodo: 'POST' }); } finally { mostrarAcceso(); } });
  $('#admin-recargar').addEventListener('click', cargar);
  try {
    const { configurado, sesion } = await api('/estado');
    if (!configurado) { mostrarAcceso('El panel no está configurado: define ADMIN_PASSWORD en .env y reinicia el servidor.'); $('#form-admin button').disabled = true; return; }
    if (sesion) { $('#admin-vista').hidden = false; cargar(); } else mostrarAcceso();
  } catch { mostrarAcceso(); }
}

document.addEventListener('DOMContentLoaded', iniciar);
