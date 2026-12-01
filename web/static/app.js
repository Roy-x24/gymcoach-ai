'use strict';
/* GymCoach AI – interfaz web.
 * Seguridad: todo texto externo (mensajes, notas, nombres) se inserta con
 * textContent / nodos de texto; nunca se inserta HTML (ver CSP en el servidor). */

// ------------------------------------------------------------------ utilidades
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
  for (const hijo of hijos.flat()) nodo.append(hijo instanceof Node ? hijo : String(hijo));
  return nodo;
}

const ETIQUETAS = {
  miercoles: 'Miércoles', sabado: 'Sábado', maquina: 'Máquina', biceps: 'Bíceps', triceps: 'Tríceps',
  gluteos: 'Glúteos', ganar_musculo: 'Ganar músculo', perder_grasa: 'Perder grasa',
  peso_corporal: 'Peso corporal',
};
const DIAS_JS = ['domingo', 'lunes', 'martes', 'miercoles', 'jueves', 'viernes', 'sabado'];

function etiqueta(valor) {
  if (ETIQUETAS[valor]) return ETIQUETAS[valor];
  const texto = String(valor).replace(/_/g, ' ');
  return texto.charAt(0).toUpperCase() + texto.slice(1);
}

function hoyISO() {
  const d = new Date();
  const mes = String(d.getMonth() + 1).padStart(2, '0');
  const dia = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${mes}-${dia}`;
}

const estado = { socio: null, opciones: null, enviando: false };
let temporizadorAviso = null;

function avisar(mensaje, esError = false) {
  const aviso = $('#aviso');
  aviso.textContent = mensaje;
  aviso.className = esError ? 'aviso error' : 'aviso';
  aviso.hidden = false;
  clearTimeout(temporizadorAviso);
  temporizadorAviso = setTimeout(() => { aviso.hidden = true; }, 5000);
}

/** Llamada a la API con la cabecera anti-CSRF; lanza Error con el detalle del servidor. */
async function api(ruta, { metodo = 'GET', cuerpo } = {}) {
  const cabeceras = { 'X-Requested-With': 'gymcoach' };
  if (cuerpo !== undefined) cabeceras['Content-Type'] = 'application/json';
  const respuesta = await fetch(`/api${ruta}`, {
    method: metodo, credentials: 'same-origin', headers: cabeceras,
    body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
  });
  let datos = null;
  try { datos = await respuesta.json(); } catch { /* sin cuerpo JSON */ }
  if (!respuesta.ok) {
    const error = new Error(typeof datos?.detail === 'string' ? datos.detail : `Error ${respuesta.status}`);
    error.estado = respuesta.status;
    throw error;
  }
  return datos;
}

/** Ejecuta una acción deshabilitando el botón y mostrando errores como aviso. */
async function conBoton(boton, accion) {
  boton.disabled = true;
  try { return await accion(); }
  catch (error) { avisar(error.message, true); return null; }
  finally { boton.disabled = false; }
}

// ---------------------------------------------------------------------- acceso
function crearChips(contenedor, nombre, valores) {
  contenedor.replaceChildren(...valores.map((valor) => el('label', { class: 'chip' },
    el('input', { type: 'checkbox', name: nombre, value: valor }), el('span', {}, etiqueta(valor)))));
}

function llenarSelect(select, valores) {
  select.replaceChildren(...valores.map((v) => el('option', { value: v }, etiqueta(v))));
}

function marcados(contenedor) {
  return $$('input:checked', contenedor).map((i) => i.value);
}

function cambiarModo(modo) {
  const entrar = modo === 'entrar';
  $('#form-entrar').hidden = !entrar;
  $('#form-registro').hidden = entrar;
  $('#tab-entrar').setAttribute('aria-selected', String(entrar));
  $('#tab-registro').setAttribute('aria-selected', String(!entrar));
}

function datosRegistro() {
  const telegram = $('#reg-telegram').value.trim();
  const datos = {
    nombre: $('#reg-nombre').value.trim(),
    edad: Number($('#reg-edad').value),
    peso_kg: Number($('#reg-peso').value),
    altura_cm: Number($('#reg-altura').value),
    nivel: $('#reg-nivel').value,
    objetivo: $('#reg-objetivo').value,
    dias_disponibles: marcados($('#reg-dias')),
    equipo: marcados($('#reg-equipo')),
  };
  if (telegram) datos.telegram_chat_id = telegram;
  return datos;
}

async function iniciarSesion(ruta, cuerpo) {
  const socio = await api(ruta, { metodo: 'POST', cuerpo });
  mostrarApp(socio);
  if (ruta === '/registro') avisar(`¡Bienvenido/a! Tu ID de socio es ${socio.id}. Guárdalo para volver a entrar.`);
}

// ------------------------------------------------------------------------ vistas
function mostrarAcceso() {
  estado.socio = null;
  $('#vista-app').hidden = true;
  $('#vista-acceso').hidden = false;
}

function iniciales(nombre) {
  const partes = String(nombre).trim().split(/\s+/).filter(Boolean);
  const letras = partes.length > 1 ? partes[0][0] + partes[partes.length - 1][0] : (partes[0] || '?').slice(0, 2);
  return letras.toUpperCase();
}

function mostrarApp(socio) {
  estado.socio = socio;
  $('#usuario-nombre').textContent = socio.nombre;
  $('#usuario-avatar').textContent = iniciales(socio.nombre);
  $('#vista-acceso').hidden = true;
  $('#vista-app').hidden = false;
  $('#mensajes').replaceChildren();
  agregarMensaje('coach', `¡Hola, ${socio.nombre}! Soy tu entrenador virtual. Puedo generar tu rutina semanal, ` +
    'registrar tu progreso y resumir tu avance. ¿Por dónde empezamos?');
  cambiarPanel('chat');
}

function cambiarPanel(nombre) {
  for (const boton of $$('.pestanas button')) {
    boton.setAttribute('aria-selected', String(boton.dataset.panel === nombre));
  }
  for (const panel of $$('.panel')) panel.hidden = panel.id !== `panel-${nombre}`;
  if (nombre === 'rutina') cargarRutina();
  if (nombre === 'progreso') cargarProgreso();
}

// -------------------------------------------------------------------------- chat
/** Nodos de texto con **negrita** (sin HTML). */
function enLinea(texto) {
  return texto.split(/(\*\*[^*]+\*\*)/).filter(Boolean).map((parte) =>
    parte.startsWith('**') && parte.endsWith('**') && parte.length > 4
      ? el('strong', {}, parte.slice(2, -2)) : parte);
}

/** Renderiza texto plano con listas y negritas de forma segura. */
function renderizarTexto(contenedor, texto) {
  let lista = null;
  for (const linea of texto.split('\n')) {
    const item = linea.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)$/);
    if (item) {
      if (!lista) { lista = el('ul'); contenedor.append(lista); }
      lista.append(el('li', {}, enLinea(item[1])));
      continue;
    }
    lista = null;
    const limpia = linea.replace(/^#{1,6}\s*/, '').trim();
    if (limpia) contenedor.append(el('p', {}, enLinea(limpia)));
  }
}

/** Avatar del coach (pesa) construido con nodos SVG. */
function avatarCoach() {
  const icono = svg('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' });
  icono.append(svg('path', { d: 'M6.5 6.5v11M17.5 6.5v11M3.5 9v6M20.5 9v6M6.5 12h11' }));
  return el('span', { class: 'avatar mini coach-avatar', 'aria-hidden': 'true' }, icono);
}

/** Añade una fila de mensaje (avatar + burbuja) y la desplaza a la vista. */
function agregarFila(rol, burbuja) {
  const fila = el('div', { class: `mensaje-fila ${rol === 'socio' ? 'socio' : 'coach'}` },
    rol === 'socio' ? '' : avatarCoach(), burbuja);
  const lista = $('#mensajes');
  lista.append(fila);
  lista.scrollTop = lista.scrollHeight;
  return fila;
}

function agregarMensaje(rol, texto) {
  const burbuja = el('div', { class: `burbuja ${rol}` });
  if (rol === 'socio') burbuja.textContent = texto;
  else renderizarTexto(burbuja, texto);
  agregarFila(rol, burbuja);
  return burbuja;
}

const ESPERA_LARGA_MS = 6000;

function indicadorEscribiendo() {
  const burbuja = el('div', { class: 'burbuja coach escribiendo', 'aria-label': 'Escribiendo' },
    el('span', { class: 'puntos' }, el('i'), el('i'), el('i')));
  const fila = agregarFila('coach', burbuja);
  // Con un modelo local la respuesta puede tardar: avisamos para que no parezca colgado.
  setTimeout(() => {
    if (!fila.isConnected) return;
    burbuja.append(el('span', { class: 'espera-texto' }, 'Pensando… el modelo puede tardar un poco.'));
    $('#mensajes').scrollTop = $('#mensajes').scrollHeight;
  }, ESPERA_LARGA_MS);
  return fila;
}

async function enviarMensaje(texto) {
  const mensaje = texto.trim();
  if (!mensaje || estado.enviando) return;
  estado.enviando = true;
  $('#enviar-chat').disabled = true;
  agregarMensaje('socio', mensaje);
  $('#entrada-chat').value = '';
  ajustarAltura();
  const espera = indicadorEscribiendo();
  try {
    const { respuesta } = await api('/chat', { metodo: 'POST', cuerpo: { mensaje } });
    espera.remove();
    agregarMensaje('coach', respuesta);
  } catch (error) {
    espera.remove();
    if (error.estado === 401) { mostrarAcceso(); avisar('Tu sesión expiró. Entra de nuevo.', true); }
    else agregarMensaje('error', error.message);
  } finally {
    estado.enviando = false;
    $('#enviar-chat').disabled = false;
    $('#entrada-chat').focus();
  }
}

function ajustarAltura() {
  const caja = $('#entrada-chat');
  caja.style.height = 'auto';
  caja.style.height = `${Math.min(caja.scrollHeight + 2, 144)}px`; // +2: borde (border-box)
}

// ------------------------------------------------------------------------ rutina
function volumen(ejercicio) {
  return `${ejercicio.series} × ${ejercicio.repeticiones}${ejercicio.medida === 'segundos' ? ' s' : ''}`;
}

function tarjetaDia(dia, hoy) {
  const lista = el('ul', { class: 'ejercicios' }, dia.ejercicios.map((e) => el('li', {},
    el('span', { class: 'ejercicio-nombre' }, e.nombre),
    el('span', { class: 'ejercicio-volumen' }, volumen(e)),
    el('span', { class: 'ejercicio-grupo' }, etiqueta(e.grupo_muscular)))));
  const n = dia.ejercicios.length;
  return el('article', { class: dia.dia === hoy ? 'dia hoy' : 'dia' },
    el('div', { class: 'dia-titulo' },
      el('div', {}, el('h3', {}, etiqueta(dia.dia)),
        el('span', { class: 'dia-meta' }, `${n} ${n === 1 ? 'ejercicio' : 'ejercicios'}`)),
      dia.dia === hoy ? el('span', { class: 'insignia' }, 'Hoy') : ''), lista);
}

function iconoCalendario() {
  const icono = svg('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' });
  icono.append(svg('rect', { x: '3.5', y: '5', width: '17', height: '15', rx: '2.5' }),
    svg('path', { d: 'M3.5 10h17M8 3v4M16 3v4' }));
  return icono;
}

async function cargarRutina() {
  const socio = estado.socio;
  const dias = socio.dias_disponibles.length;
  $('#rutina-perfil').replaceChildren(
    el('span', { class: 'pastilla' }, etiqueta(socio.nivel)),
    el('span', { class: 'pastilla' }, etiqueta(socio.objetivo)),
    el('span', { class: 'pastilla' }, `${dias} ${dias === 1 ? 'día' : 'días'} por semana`));
  try {
    const { dias } = await api('/rutina');
    const hoy = DIAS_JS[new Date().getDay()];
    const contenido = $('#rutina-contenido');
    $('#boton-generar').textContent = dias.length ? 'Regenerar mi rutina' : 'Generar mi rutina';
    if (!dias.length) {
      contenido.replaceChildren(el('div', { class: 'vacio' }, iconoCalendario(),
        el('p', {}, 'Aún no tienes una rutina. Pulsa «Generar mi rutina» para crear una con tu nivel, objetivo, días y equipo.')));
      return;
    }
    contenido.replaceChildren(...dias.map((d) => tarjetaDia(d, hoy)));
  } catch (error) { manejarError(error); }
}

async function generarRutina() {
  const nueva = await conBoton($('#boton-generar'), () => api('/rutina/generar', { metodo: 'POST' }));
  if (nueva) { avisar('Rutina generada y guardada.'); cargarRutina(); }
}

// ---------------------------------------------------------------------- progreso
const ICONOS_ESTADISTICA = {
  registros: 'M8 4h8M8 4a2 2 0 0 0-2 2v13a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1V6a2 2 0 0 0-2-2M9 10h6M9 14h4',
  entrenos: 'M6.5 6.5v11M17.5 6.5v11M3.5 9v6M20.5 9v6M6.5 12h11',
  peso: 'M4 19V5M4 19h16M7.5 15l4-4.5 3 3L20 7',
};

function estadistica(valor, rotulo, icono, clase = '') {
  const dibujo = svg('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' });
  dibujo.append(svg('path', { d: ICONOS_ESTADISTICA[icono] }));
  return el('div', { class: `estadistica ${clase}`.trim() },
    el('span', { class: 'estadistica-icono' }, dibujo),
    el('div', {}, el('b', {}, valor), el('span', {}, rotulo)));
}

function resumenProgreso(r) {
  const v = r.variacion_peso_kg;
  const variacion = v == null ? '—' : `${v > 0 ? '+' : ''}${v.toFixed(1)} kg`;
  const clase = v == null || v === 0 ? '' : (v < 0 ? 'baja' : 'sube');
  $('#prog-resumen').replaceChildren(
    estadistica(r.total_registros, 'Registros', 'registros'),
    estadistica(r.entrenamientos_completados, 'Entrenamientos completados', 'entrenos'),
    estadistica(variacion, 'Variación de peso', 'peso', clase));
}

const SVG = 'http://www.w3.org/2000/svg';
function svg(etiquetaSvg, atributos = {}, texto) {
  const nodo = document.createElementNS(SVG, etiquetaSvg);
  for (const [k, v] of Object.entries(atributos)) nodo.setAttribute(k, v);
  if (texto !== undefined) nodo.textContent = texto;
  return nodo;
}

function graficoPeso(registros) {
  const contenedor = $('#prog-grafico');
  const puntos = [...registros].reverse();
  if (puntos.length < 2) {
    contenedor.replaceChildren(el('p', { class: 'suave' }, 'Registra al menos dos días para ver la evolución.'));
    return;
  }
  const ancho = 560, alto = 190, margen = { x: 40, arriba: 14, abajo: 24 };
  const pesos = puntos.map((p) => p.peso_kg);
  const minimo = Math.min(...pesos) - 0.5, maximo = Math.max(...pesos) + 0.5;
  const x = (i) => margen.x + (i * (ancho - margen.x - 10)) / (puntos.length - 1);
  const y = (peso) => margen.arriba + ((maximo - peso) * (alto - margen.arriba - margen.abajo)) / (maximo - minimo);
  const grafico = svg('svg', { viewBox: `0 0 ${ancho} ${alto}`, 'aria-hidden': 'true' });
  const degradado = svg('linearGradient', { id: 'degradado-peso', x1: '0', y1: '0', x2: '0', y2: '1' });
  degradado.append(svg('stop', { class: 'tope', offset: '0' }), svg('stop', { class: 'base', offset: '1' }));
  const defs = svg('defs');
  defs.append(degradado);
  grafico.append(defs);
  for (const peso of [maximo, (maximo + minimo) / 2, minimo]) {
    grafico.append(svg('line', { class: 'rejilla', x1: margen.x, x2: ancho - 10, y1: y(peso), y2: y(peso) }),
      svg('text', { x: 2, y: y(peso) + 4 }, peso.toFixed(1)));
  }
  const coordenadas = puntos.map((p, i) => `${x(i)},${y(p.peso_kg)}`);
  const suelo = alto - margen.abajo;
  grafico.append(svg('polygon', { class: 'area',
    points: [`${x(0)},${suelo}`, ...coordenadas, `${x(puntos.length - 1)},${suelo}`].join(' ') }));
  grafico.append(svg('polyline', { class: 'linea', points: coordenadas.join(' ') }));
  puntos.forEach((p, i) => grafico.append(svg('circle', { class: 'punto', cx: x(i), cy: y(p.peso_kg), r: 3.5 })));
  grafico.append(svg('text', { x: margen.x, y: alto - 4 }, puntos[0].fecha),
    svg('text', { x: ancho - 10, y: alto - 4, 'text-anchor': 'end' }, puntos[puntos.length - 1].fecha));
  contenedor.replaceChildren(grafico);
}

function tablaProgreso(registros) {
  $('#prog-vacio').hidden = registros.length > 0;
  $('#prog-tabla tbody').replaceChildren(...registros.map((r) => el('tr', {},
    el('td', {}, r.fecha), el('td', {}, `${r.peso_kg.toFixed(1)} kg`),
    el('td', { class: r.entrenamiento_completado ? 'si' : 'no' }, r.entrenamiento_completado ? '✓ Sí' : '—'),
    el('td', { class: 'notas' }, r.notas ?? ''))));
}

async function cargarProgreso() {
  try {
    const datos = await api('/progreso');
    resumenProgreso(datos);
    graficoPeso(datos.registros);
    tablaProgreso(datos.registros);
    const ultimo = datos.registros[0]?.peso_kg ?? estado.socio.peso_kg;
    if (!$('#prog-peso').value) $('#prog-peso').value = ultimo;
  } catch (error) { manejarError(error); }
  $('#prog-fecha').value ||= hoyISO();
  $('#prog-fecha').max = hoyISO();
}

async function guardarProgreso() {
  const notas = $('#prog-notas').value.trim();
  const cuerpo = {
    fecha: $('#prog-fecha').value, peso_kg: Number($('#prog-peso').value),
    entrenamiento_completado: $('#prog-completado').checked,
  };
  if (notas) cuerpo.notas = notas;
  const guardado = await conBoton($('#form-progreso button'), () => api('/progreso', { metodo: 'POST', cuerpo }));
  if (guardado) {
    avisar('Registro guardado.');
    $('#prog-notas').value = '';
    cargarProgreso();
  }
}

function manejarError(error) {
  if (error.estado === 401) { mostrarAcceso(); avisar('Tu sesión expiró. Entra de nuevo.', true); }
  else avisar(error.message, true);
}

// ------------------------------------------------------------------- arranque
function conectarEventos() {
  for (const boton of $$('.segmento button')) boton.addEventListener('click', () => cambiarModo(boton.dataset.modo));
  for (const boton of $$('.pestanas button')) boton.addEventListener('click', () => cambiarPanel(boton.dataset.panel));
  $('#form-entrar').addEventListener('submit', (e) => {
    e.preventDefault();
    conBoton($('#form-entrar button'), () => iniciarSesion('/entrar', { socio_id: Number($('#entrar-id').value) }));
  });
  $('#form-registro').addEventListener('submit', (e) => {
    e.preventDefault();
    conBoton($('#form-registro button[type=submit]'), () => iniciarSesion('/registro', datosRegistro()));
  });
  $('#boton-salir').addEventListener('click', async () => {
    try { await api('/salir', { metodo: 'POST' }); } finally { mostrarAcceso(); }
  });
  $('#boton-generar').addEventListener('click', generarRutina);
  $('#form-progreso').addEventListener('submit', (e) => { e.preventDefault(); guardarProgreso(); });
  $('#form-chat').addEventListener('submit', (e) => { e.preventDefault(); enviarMensaje($('#entrada-chat').value); });
  $('#entrada-chat').addEventListener('input', ajustarAltura);
  $('#entrada-chat').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); enviarMensaje(e.target.value); }
  });
  for (const chip of $$('.chip-sugerencia')) chip.addEventListener('click', () => enviarMensaje(chip.dataset.texto));
}

async function iniciar() {
  conectarEventos();
  try {
    estado.opciones = await api('/opciones');
    llenarSelect($('#reg-nivel'), estado.opciones.niveles);
    llenarSelect($('#reg-objetivo'), estado.opciones.objetivos);
    crearChips($('#reg-dias'), 'dias', estado.opciones.dias);
    crearChips($('#reg-equipo'), 'equipo', estado.opciones.equipo.filter((e) => e !== 'peso_corporal'));
    mostrarApp(await api('/yo'));
  } catch (error) {
    mostrarAcceso();
    if (error.estado && error.estado !== 401) avisar(error.message, true);
  }
}

document.addEventListener('DOMContentLoaded', iniciar);
