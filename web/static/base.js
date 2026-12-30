'use strict';
/* GymCoach AI – utilidades que comparten la portada, la app y el panel. Se carga antes que los demás scripts.
 * Seguridad: todo texto externo se inserta como nodo de texto; nunca se inserta HTML (ver CSP en el servidor). */

const $ = (selector, raiz = document) => raiz.querySelector(selector);
const $$ = (selector, raiz = document) => [...raiz.querySelectorAll(selector)];

/** Crea un elemento; los hijos de tipo texto se insertan como nodos de texto. */
function el(etiqueta, atributos = {}, ...hijos) {
  const nodo = document.createElement(etiqueta);
  for (const [clave, valor] of Object.entries(atributos)) {
    if (valor === false || valor == null) continue;
    if (clave === 'class') nodo.className = valor;
    else nodo.setAttribute(clave, valor === true ? '' : valor);
  }
  for (const hijo of hijos.flat()) {
    if (hijo == null || hijo === false) continue; // permite `condicion ? nodo : null`
    nodo.append(hijo instanceof Node ? hijo : String(hijo));
  }
  return nodo;
}

const SVG = 'http://www.w3.org/2000/svg';
function svg(etiqueta, atributos = {}, texto) {
  const nodo = document.createElementNS(SVG, etiqueta);
  for (const [clave, valor] of Object.entries(atributos)) nodo.setAttribute(clave, valor);
  if (texto !== undefined) nodo.textContent = texto;
  return nodo;
}

/** Ícono de `iconos.svg`. Siempre decorativo: el texto o el `aria-label` va aparte. */
function icono(nombre) {
  const dibujo = svg('svg', { class: 'icono', 'aria-hidden': 'true' });
  dibujo.append(svg('use', { href: `/static/iconos.svg#${nombre}` }));
  return dibujo;
}

// ---------------------------------------------------------------------- textos
const plural = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;
const sinAcentos = (texto) => texto.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase();
/** «28 dic 2026» */
const fechaCorta = (iso) => new Date(`${iso.slice(0, 10)}T12:00`).toLocaleDateString('es', { day: 'numeric', month: 'short', year: 'numeric' });
/** «lun, 28 dic, 08:15» */
const fechaHora = (iso) => new Date(iso).toLocaleString('es', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
const horaDe = (iso) => iso.slice(11, 16);

/** Cuándo vence una membresía, a partir de los días que faltan (negativos si ya venció). */
function textoVence(dias) {
  if (dias < 0) return `venció hace ${plural(-dias, 'día', 'días')}`;
  if (dias === 0) return 'vence hoy';
  return dias === 1 ? 'vence mañana' : `vence en ${dias} días`;
}

const kilos = (valor) => String(Math.round(valor * 100) / 100).replace('.', ',');
/** Récord de un ejercicio: con carga, por tiempo o por repeticiones. */
function textoRecord(p) {
  const r = p.records;
  if (r.carga) return `${kilos(r.carga.valor)} kg × ${r.carga.repeticiones}`;
  if (r.repeticiones) return `${r.repeticiones.valor} ${p.medida === 'segundos' ? 's' : 'reps'}`;
  return '—';
}

// ----------------------------------------------------------- piezas compartidas
/** Conversación en orden cronológico (la API la entrega al revés). `mio` dice qué mensajes escribió quien mira. */
function hilo(mensajes, mio, vacio) {
  if (!mensajes.length) return el('p', { class: 'suave' }, vacio);
  return el('ol', { class: 'hilo' }, [...mensajes].reverse().map((m) => {
    const propio = mio(m);
    return el('li', { class: propio ? 'propio' : null },
      el('small', {}, el('b', {}, propio && m.del_socio ? 'Tú' : m.autor), ` ${fechaHora(m.fecha)}`),
      el('p', {}, m.texto));
  }));
}

/** Muestra las primeras filas y, detrás de `ancla`, un botón para ver el resto. */
function pintarPorPartes(contenedor, filas, rotulo, ancla = contenedor, maximo = 6) {
  $('.ver-todo', ancla.parentElement)?.remove();
  contenedor.replaceChildren(...filas.slice(0, maximo));
  if (filas.length <= maximo) return;
  const boton = el('button', { type: 'button', class: 'boton secundario ver-todo' }, `Ver ${rotulo} (${filas.length})`);
  boton.addEventListener('click', () => {
    contenedor.append(...filas.slice(maximo));
    boton.remove();
    $('button', filas[maximo])?.focus(); // quien usa teclado sigue donde estaba
  });
  ancla.after(boton);
}

/** Fecha de una clase como bloque de agenda: «lun 28 dic». */
function bloqueFecha(iso) {
  const fecha = new Date(iso);
  const parte = (formato) => fecha.toLocaleDateString('es', formato);
  return el('time', { datetime: iso, class: 'agenda-fecha' }, el('span', {}, parte({ weekday: 'short' })),
    el('b', {}, fecha.getDate()), el('span', {}, parte({ month: 'short' })));
}

const MAX_ROTULADAS = 8;
const numero = (n) => String(n).replace('.', ',');

/** Barras de una sola serie. `datos`: { rotulo, valor, texto, actual }. Con pocas barras se rotulan todas;
 * con muchas, la mayor y la actual (el resto, al pasar el cursor). Los valores también van en una lista para lectores. */
function graficaBarras(datos) {
  const ancho = 360, base = 118, alto = 138, techo = 18, radio = 3;
  const maximo = Math.max(1, ...datos.map((d) => d.valor));
  const paso = ancho / datos.length;
  const grosor = Math.min(28, paso - 4);
  const cada = Math.ceil(datos.length / MAX_ROTULADAS);
  const dibujo = svg('svg', { viewBox: `0 0 ${ancho} ${alto}`, 'aria-hidden': 'true' });
  dibujo.append(svg('line', { class: 'suelo', x1: 0, x2: ancho, y1: base, y2: base }));
  datos.forEach((d, i) => {
    const centro = i * paso + paso / 2;
    const y = base - ((base - techo) * d.valor) / maximo;
    const fijo = d.actual || d.valor === maximo || datos.length <= MAX_ROTULADAS;
    const grupo = svg('g', { class: `barra-dato${d.actual ? ' actual' : ''}` });
    grupo.append(svg('rect', { class: 'zona', x: i * paso, y: 0, width: paso, height: alto }));
    if (base - y > radio) {
      grupo.append(svg('path', { d: `M${centro - grosor / 2} ${base}V${y + radio}q0 ${-radio} ${radio} ${-radio}h${grosor - 2 * radio}q${radio} 0 ${radio} ${radio}V${base}z` }));
    }
    grupo.append(svg('text', { class: fijo ? 'valor fijo' : 'valor', x: centro, y: y - 5, 'text-anchor': 'middle' }, numero(d.valor)));
    if (i % cada === 0) grupo.append(svg('text', { x: centro, y: alto - 4, 'text-anchor': 'middle' }, d.rotulo));
    dibujo.append(grupo);
  });
  return el('figure', { class: 'grafica-barras' }, dibujo,
    el('ul', { class: 'solo-lectores' }, datos.map((d) => el('li', {}, d.texto))));
}

/** Afluencia por hora con su explicación, o el motivo de que aún no exista. */
function bloqueAfluencia(datos) {
  if (!datos.length) return [el('p', { class: 'suave' }, 'Aún no hay suficientes entradas registradas para calcularlo.')];
  const ahora = new Date();
  const maximo = Math.max(...datos.map((d) => d.media));
  const punta = new Intl.ListFormat('es').format(datos.filter((d) => d.media === maximo).map((d) => `${d.hora}:00`));
  const dia = ahora.toLocaleDateString('es', { weekday: 'long' }).replace(/o$/, 'os'); // «los sábados», «los martes»
  return [
    el('p', { class: 'suave' }, `Los ${dia} entra más gente a las ${punta}.`),
    graficaBarras(datos.map((d) => ({ rotulo: `${d.hora} h`, valor: d.media, actual: d.hora === ahora.getHours(), texto: `${d.hora}:00, ${numero(d.media)} entradas de media` }))),
    el('p', { class: 'nota' }, `Entradas por hora, media de las últimas 4 semanas.${datos.some((d) => d.hora === ahora.getHours()) ? ' La barra destacada es la hora actual.' : ''}`),
  ];
}
