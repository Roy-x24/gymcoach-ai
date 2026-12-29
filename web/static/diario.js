'use strict';
/* GymCoach AI – diario de comidas y agua (pestaña Nutrición). Compara lo consumido con el
 * objetivo orientativo de la estimación. Usa utilidades globales de app.js y nutricion.js. */

const VASO_ML = 250;
const MOMENTOS = ['desayuno', 'almuerzo', 'merienda', 'cena', 'otro'];
const diario = { fecha: null, datos: null, objetivo: null, alimentos: null, base: null };

const esHoy = () => diario.fecha === hoyISO();

function momentoAhora() {
  const hora = new Date().getHours();
  if (hora < 11) return 'desayuno';
  if (hora < 15) return 'almuerzo';
  if (hora < 18) return 'merienda';
  return 'cena';
}

async function cargarAlimentos() {
  if (diario.alimentos) return diario.alimentos;
  try {
    const respuesta = await fetch('/static/alimentos.json', { credentials: 'same-origin' });
    diario.alimentos = respuesta.ok ? await respuesta.json() : [];
  } catch { diario.alimentos = []; }
  return diario.alimentos;
}

function medidor(rotulo, actual, meta, unidad, clase) {
  const porcentaje = meta ? Math.min(100, Math.round((100 * actual) / meta)) : 0;
  const barra = svg('svg', { viewBox: '0 0 100 6', preserveAspectRatio: 'none', class: 'macro-barra', 'aria-hidden': 'true' });
  barra.append(svg('rect', { class: 'fondo', x: '0', y: '0', width: '100', height: '6', rx: '3' }),
    svg('rect', { class: `relleno ${actual > meta ? 'exceso' : ''}`, x: '0', y: '0', width: String(Math.max(porcentaje, actual ? 3 : 0)), height: '6', rx: '3' }));
  return el('div', { class: `medidor ${clase}` },
    el('span', { class: 'macro-rotulo' }, rotulo),
    el('b', {}, `${miles(Math.round(actual))}`, el('small', {}, ` / ${miles(meta)} ${unidad}`)), barra);
}

function vasos(mlActuales, metaMl) {
  const total = Math.max(Math.ceil(metaMl / VASO_ML), Math.ceil(mlActuales / VASO_ML), 1);
  const llenos = Math.floor(mlActuales / VASO_ML);
  return el('div', { class: 'vasos', role: 'group', 'aria-label': 'Vasos de agua' },
    Array.from({ length: total }, (_, i) => {
      const boton = el('button', { type: 'button', class: `vaso ${i < llenos ? 'lleno' : ''}`, 'aria-label': `${i + 1} vasos`, 'aria-pressed': String(i < llenos) }, icono('agua'));
      // Pulsar el vaso N fija N vasos; pulsar el último lleno quita uno.
      boton.addEventListener('click', () => guardarAgua(i + 1 === llenos ? i * VASO_ML : (i + 1) * VASO_ML));
      return boton;
    }));
}

function filaComida(c) {
  const borrar = el('button', { type: 'button', class: 'comida-borrar', 'aria-label': `Quitar ${c.descripcion}` }, icono('cerrar'));
  borrar.addEventListener('click', () => quitarComida(c.id, borrar));
  return el('li', {}, el('span', { class: 'comida-desc' }, c.descripcion),
    el('span', { class: 'comida-kcal' }, `${c.kcal} kcal${c.proteina_g ? ` · ${decimal(c.proteina_g)} g prot.` : ''}`), borrar);
}

function pintarDiario() {
  const d = diario.datos;
  const o = diario.objetivo;
  if (!d || !o) return;
  const aguaMeta = Math.round(o.agua_litros * 1000);
  const grupos = MOMENTOS.map((m) => ({ m, items: d.comidas.filter((c) => c.momento === m) })).filter((g) => g.items.length);
  const agregar = el('button', { type: 'button', class: 'boton primario compacto' }, '+ Añadir comida');
  agregar.addEventListener('click', abrirComida);

  $('#titulo-diario').textContent = esHoy() ? 'Diario de hoy' : `Diario del ${diario.fecha}`;
  $('#diario-siguiente').disabled = esHoy();
  $('#diario-contenido').replaceChildren(
    el('div', { class: 'medidores' },
      medidor('Calorías', d.kcal, o.calorias_objetivo, 'kcal', 'kcal'),
      medidor('Proteína', d.proteina_g, o.proteina.gramos, 'g', 'proteina')),
    el('div', { class: 'agua' },
      el('div', { class: 'agua-cabecera' }, el('b', {}, `Agua: ${decimal(Math.round(d.agua_ml / 100) / 10)} L`), el('span', { class: 'suave' }, ` de ${decimal(o.agua_litros)} L`)),
      vasos(d.agua_ml, aguaMeta)),
    el('div', { class: 'comidas-dia' },
      grupos.length ? grupos.map((g) => el('section', {}, el('h4', {}, etiqueta(g.m)), el('ul', {}, g.items.map(filaComida))))
        : el('p', { class: 'suave' }, 'Todavía no anotaste comidas este día.'),
      agregar));
}

async function cargarDiario() {
  diario.fecha ||= hoyISO();
  try {
    diario.datos = await api(`/diario?fecha=${diario.fecha}`);
    pintarDiario();
  } catch (error) { manejarError(error); }
}

function moverDia(delta) {
  const fecha = sumarDias(deISO(diario.fecha), delta);
  if (aISO(fecha) > hoyISO()) return;
  diario.fecha = aISO(fecha);
  cargarDiario();
}

async function guardarAgua(ml) {
  try { diario.datos = await api('/diario/agua', { metodo: 'PUT', cuerpo: { fecha: diario.fecha, ml: Math.max(0, ml) } }); pintarDiario(); }
  catch (error) { avisar(error.message, true); }
}

async function quitarComida(id, boton) {
  const datos = await conBoton(boton, () => api(`/diario/comida/${id}?fecha=${diario.fecha}`, { metodo: 'DELETE' }));
  if (datos) { diario.datos = datos; pintarDiario(); }
}

// ------------------------------------------------------------------ diálogo de comida
function actualizarVistaPrevia() {
  const base = diario.base;
  const porciones = Number($('#comida-porciones').value) || 1;
  if (!base) return;
  $('#comida-descripcion').value = porciones === 1 ? `${base.nombre} (${base.porcion})` : `${base.nombre} ×${decimal(porciones)} (${base.porcion})`;
  $('#comida-kcal').value = String(Math.round(base.kcal * porciones));
  $('#comida-proteina').value = String(Math.round(base.proteina * porciones * 10) / 10);
}

function pintarSugerencias() {
  const texto = $('#comida-buscar').value.trim().toLowerCase();
  const lista = (diario.alimentos ?? []).filter((a) => !texto || a.nombre.toLowerCase().includes(texto)).slice(0, 8);
  $('#comida-sugerencias').replaceChildren(...lista.map((a) => {
    const boton = el('button', { type: 'button', class: 'alimento' }, el('b', {}, a.nombre), el('small', {}, `${a.porcion} · ${a.kcal} kcal`));
    boton.addEventListener('click', () => { diario.base = a; $('#comida-porciones').value = '1'; actualizarVistaPrevia(); });
    return boton;
  }));
}

async function abrirComida() {
  await cargarAlimentos();
  diario.base = null;
  $('#form-comida').reset();
  $('#comida-momento').value = momentoAhora();
  $('#comida-porciones').value = '1';
  pintarSugerencias();
  abrirDialogo($('#dialogo-comida'));
}

async function guardarComida() {
  const cuerpo = {
    fecha: diario.fecha, momento: $('#comida-momento').value, descripcion: $('#comida-descripcion').value.trim(),
    kcal: Math.round(Number($('#comida-kcal').value)), proteina_g: Number($('#comida-proteina').value) || 0,
  };
  const datos = await conBoton($('#form-comida button[type=submit]'), () => api('/diario/comida', { metodo: 'POST', cuerpo }));
  if (!datos) return;
  diario.datos = datos;
  $('#dialogo-comida').close();
  avisar('Comida anotada.');
  pintarDiario();
}

document.addEventListener('DOMContentLoaded', () => {
  $('#diario-anterior').addEventListener('click', () => moverDia(-1));
  $('#diario-siguiente').addEventListener('click', () => moverDia(1));
  $('#comida-buscar').addEventListener('input', pintarSugerencias);
  $('#comida-porciones').addEventListener('input', actualizarVistaPrevia);
  $('#form-comida').addEventListener('submit', (e) => { e.preventDefault(); guardarComida(); });
});
