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
  for (const hijo of hijos.flat()) {
    if (hijo == null || hijo === false) continue; // permite `condicion ? nodo : null`
    nodo.append(hijo instanceof Node ? hijo : String(hijo));
  }
  return nodo;
}

/** Ícono de `iconos.svg`. Siempre decorativo: el texto o el `aria-label` va aparte. */
function icono(nombre) {
  const dibujo = svg('svg', { class: 'icono', 'aria-hidden': 'true' });
  dibujo.append(svg('use', { href: `/static/iconos.svg#${nombre}` }));
  return dibujo;
}

const ETIQUETAS = {
  miercoles: 'Miércoles', sabado: 'Sábado', maquina: 'Máquina', biceps: 'Bíceps', triceps: 'Tríceps',
  gluteos: 'Glúteos', ganar_musculo: 'Ganar músculo', perder_grasa: 'Perder grasa',
  peso_corporal: 'Peso corporal', tecnico: 'Técnico',
};
const DIAS_JS = ['domingo', 'lunes', 'martes', 'miercoles', 'jueves', 'viernes', 'sabado'];
const DIAS_SEMANA = ['lunes', 'martes', 'miercoles', 'jueves', 'viernes', 'sabado', 'domingo'];
const LETRAS_DIA = { lunes: 'L', martes: 'M', miercoles: 'X', jueves: 'J', viernes: 'V', sabado: 'S', domingo: 'D' };

const diaDeHoy = () => DIAS_JS[new Date().getDay()];
const plural = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;
const totalSeries = (dia) => dia.ejercicios.reduce((suma, e) => suma + e.series, 0);

/** Próximo día de entrenamiento después de `hoy` (cíclico), o null. */
function proximoEntreno(dias, hoy) {
  const orden = DIAS_SEMANA.indexOf(hoy);
  for (let paso = 1; paso <= 7; paso += 1) {
    const dia = DIAS_SEMANA[(orden + paso) % 7];
    if (dias.some((d) => d.dia === dia)) return dia;
  }
  return null;
}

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
  const cabeceras = { 'X-Requested-With': 'gymcoach', ...cabeceraDemo() };
  if (cuerpo !== undefined) cabeceras['Content-Type'] = 'application/json';
  const respuesta = await fetch(`/api${ruta}`, {
    method: metodo, credentials: 'same-origin', headers: cabeceras,
    body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
  });
  let datos = null;
  try { datos = await respuesta.json(); } catch { /* sin cuerpo JSON */ }
  if (!respuesta.ok) {
    revisarDemo(respuesta.status);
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
  const datos = {
    nombre: $('#reg-nombre').value.trim(),
    sexo: $('#reg-sexo').value,
    edad: Number($('#reg-edad').value),
    peso_kg: Number($('#reg-peso').value),
    altura_cm: Number($('#reg-altura').value),
    nivel: $('#reg-nivel').value,
    objetivo: $('#reg-objetivo').value,
    dias_disponibles: marcados($('#reg-dias')),
    equipo: marcados($('#reg-equipo')),
  };
  return datos;
}

async function iniciarSesion(ruta, cuerpo) {
  const socio = await api(ruta, { metodo: 'POST', cuerpo });
  if (socio.permisos?.length) { location.assign('/admin'); return; }
  mostrarApp(socio);
  if (ruta !== '/entrar') avisar('¡Cuenta creada! Bienvenido/a a GymCoach AI.');
}

// ------------------------------------------------------------------------ vistas
function mostrarAcceso() {
  estado.socio = null;
  limpiarDatosLocales();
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
  $('#ir-panel').hidden = !socio.permisos?.length;
  $('#usuario-nombre').textContent = socio.nombre;
  $('#usuario-avatar').textContent = iniciales(socio.nombre);
  $('#vista-acceso').hidden = true;
  $('#vista-app').hidden = false;
  $('#mensajes').replaceChildren();
  agregarMensaje('coach', `¡Hola, ${socio.nombre}! Soy tu entrenador virtual. Puedo generar tu rutina semanal, ` +
    'registrar tu progreso y resumir tu avance. ¿Por dónde empezamos?');
  cambiarPanel('chat');
  mostrarHoy();
  avisoGimnasio();
}

// ------------------------------------------------------------ tarjeta «Hoy»
function botonAccion(texto, tipo, accion) {
  const boton = el('button', { type: 'button', class: `boton ${tipo} compacto` }, texto);
  boton.addEventListener('click', () => accion(boton));
  return boton;
}

/** Resumen del día bajo el saludo del chat: entreno de hoy, descanso o rutina pendiente. */
function tarjetaHoy(dias, hechoHoy = false) {
  const hoy = diaDeHoy();
  const sesion = dias.find((d) => d.dia === hoy);
  const cabecera = (titulo, detalle) => el('div', { class: 'hoy-cabecera' },
    el('span', { class: 'hoy-etiqueta' }, `Hoy · ${etiqueta(hoy)}`),
    el('h3', {}, titulo), el('p', { class: 'suave' }, detalle));

  let cuerpo;
  let acciones;
  if (!dias.length) {
    cuerpo = cabecera('Aún no tienes rutina', 'Créala en un clic según tu nivel, objetivo, días y equipo.');
    acciones = [botonAccion('Generar mi rutina', 'primario', async (boton) => {
      const nueva = await conBoton(boton, () => api('/rutina/generar', { metodo: 'POST' }));
      if (nueva) { avisar('Rutina generada y guardada.'); mostrarHoy(); }
    })];
  } else if (!sesion) {
    const proximo = proximoEntreno(dias, hoy);
    cuerpo = cabecera('Día de descanso', proximo
      ? `Recupera energía: tu próximo entreno es el ${etiqueta(proximo).toLowerCase()}.`
      : 'Recupera energía para tu próximo entreno.');
    acciones = [botonAccion('Ver mi rutina', 'secundario', () => cambiarPanel('rutina'))];
  } else {
    const resumen = `${plural(sesion.ejercicios.length, 'ejercicio', 'ejercicios')} · ` +
      `${plural(totalSeries(sesion), 'serie', 'series')}`;
    cuerpo = [
      hechoHoy ? cabecera('¡Entreno de hoy completado!', `${resumen}. Buen trabajo: mira tu racha en Mi progreso.`)
        : cabecera('Toca entrenar', `${resumen}. Toca un ejercicio para ver cómo se hace.`),
      el('ul', { class: 'hoy-lista' }, sesion.ejercicios.map((e) => el('li', { class: `g-${e.grupo_muscular}` },
        botonEjercicio(e, 'hoy-ejercicio'), el('span', { class: 'ejercicio-volumen' }, volumen(e))))),
    ];
    acciones = hechoHoy
      ? [botonAccion('Ver mi progreso', 'primario', () => cambiarPanel('progreso')),
        botonAccion('Repetir entreno', 'secundario', () => iniciarEntreno(sesion))]
      : [botonAccion([icono('reproducir'), 'Empezar entreno'], 'primario', () => iniciarEntreno(sesion)),
        botonAccion('Ver rutina completa', 'secundario', () => cambiarPanel('rutina'))];
  }
  return el('section', { class: 'resumen-hoy', id: 'tarjeta-hoy', 'aria-label': 'Tu día de hoy' },
    cuerpo, el('div', { class: 'hoy-acciones' }, acciones));
}

async function mostrarHoy() {
  let dias;
  let hechoHoy = false;
  try { ({ dias } = await api('/rutina')); } catch { return; } // es un extra: el chat funciona sin ella
  try {
    const { registros } = await api('/progreso?limite=1');
    hechoHoy = registros[0]?.fecha === hoyISO() && registros[0].entrenamiento_completado;
  } catch { /* sin progreso: se muestra como pendiente */ }
  const tarjeta = tarjetaHoy(dias, hechoHoy);
  const anterior = $('#tarjeta-hoy');
  if (anterior) { anterior.replaceWith(tarjeta); return; }
  const saludo = $('#mensajes').firstElementChild;
  if (saludo) saludo.after(tarjeta);
}

function cambiarPanel(nombre) {
  for (const boton of $$('.pestanas button')) {
    boton.setAttribute('aria-selected', String(boton.dataset.panel === nombre));
    boton.tabIndex = boton.dataset.panel === nombre ? 0 : -1;
  }
  for (const panel of $$('.panel')) panel.hidden = panel.id !== `panel-${nombre}`;
  window.scrollTo(0, 0);
  if (nombre === 'rutina') cargarRutina();
  if (nombre === 'progreso') cargarProgreso();
  if (nombre === 'nutricion') cargarNutricion();
  if (nombre === 'gimnasio') cargarGimnasio();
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
  const texto = el('span', { class: 'espera-texto' }, 'Enviando tu mensaje');
  burbuja.append(texto);
  let ultimo = '';
  setTimeout(() => { if (fila.isConnected && ultimo) texto.textContent = `${ultimo}. Puede tardar un poco.`; }, ESPERA_LARGA_MS);
  return { quitar: () => fila.remove(), paso: (p) => { ultimo = p; texto.textContent = p; } };
}

/** Pide la respuesta y avisa de cada paso. El texto llega entero al final, ya revisado por el servidor. */
async function conversar(mensaje, alPaso) {
  const r = await fetch('/api/chat/flujo', {
    method: 'POST', credentials: 'same-origin',
    headers: { 'X-Requested-With': 'gymcoach', 'Content-Type': 'application/json', ...cabeceraDemo() }, body: JSON.stringify({ mensaje }),
  });
  if (!r.ok) {
    revisarDemo(r.status);
    const datos = await r.json().catch(() => null);
    const error = new Error(typeof datos?.detail === 'string' ? datos.detail : 'No se pudo enviar el mensaje.');
    error.estado = r.status;
    throw error;
  }
  const lector = r.body.pipeThrough(new TextDecoderStream()).getReader();
  let resto = '';
  let final = null;
  for (;;) {
    const { value, done } = await lector.read();
    if (done) break;
    const lineas = (resto + value).split('\n');
    resto = lineas.pop();
    for (const linea of lineas.filter(Boolean)) {
      const evento = JSON.parse(linea);
      if (evento.paso) alPaso(evento.paso); else final = evento;
    }
  }
  if (!final) throw new Error('Se cortó la conexión antes de terminar. Revisa tus datos y vuelve a intentarlo.');
  if (final.error) throw new Error(final.error);
  return final;
}

/** Cambio que propone el agente: antes y después de cada dato, con confirmar o cancelar. */
function burbujaPropuesta(p) {
  const responder = (texto, rotulo, tipo) => {
    const b = el('button', { type: 'button', class: `boton ${tipo} compacto` }, rotulo);
    b.addEventListener('click', () => enviarMensaje(texto));
    return b;
  };
  const burbuja = el('div', { class: 'burbuja coach propuesta' }, el('p', {}, `${p.titulo}:`),
    el('dl', {}, p.cambios.map((c) => el('div', {}, el('dt', {}, c.campo),
      el('dd', {}, el('span', {}, 'Antes'), el('span', { class: 'antes' }, c.antes)),
      el('dd', {}, el('span', {}, 'Después'), el('span', {}, c.despues))))),
    el('div', { class: 'propuesta-acciones' }, responder('Sí', 'Guardar cambio', 'primario'), responder('No', 'No cambiar', 'secundario')));
  agregarFila('coach', burbuja);
  return burbuja;
}

async function enviarMensaje(texto) {
  const mensaje = texto.trim();
  if (!mensaje || estado.enviando) return;
  estado.enviando = true;
  $('#enviar-chat').disabled = true;
  for (const b of $$('.propuesta-acciones')) b.remove(); // la propuesta solo vale para este mensaje
  agregarMensaje('socio', mensaje);
  $('#entrada-chat').value = '';
  ajustarAltura();
  const espera = indicadorEscribiendo();
  try {
    const { respuesta, agentes, pasos, propuesta } = await conversar(mensaje, espera.paso);
    espera.quitar();
    const burbuja = propuesta ? burbujaPropuesta(propuesta) : agregarMensaje('coach', respuesta);
    if (!propuesta) mostrarHoy();
    if (agentes?.length) {
      burbuja.append(el('details', { class: 'agentes' },
        el('summary', {}, agentes.map(etiqueta).join(', ')),
        el('ol', {}, (pasos || []).map((paso) => el('li', {}, paso)))));
    }
  } catch (error) {
    espera.quitar();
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
  const lista = el('ul', { class: 'ejercicios' }, dia.ejercicios.map((e) => el('li', { class: `g-${e.grupo_muscular}` },
    botonEjercicio(e),
    el('span', { class: 'ejercicio-volumen' }, volumen(e)),
    el('span', { class: 'ejercicio-grupo' }, etiqueta(e.grupo_muscular)),
    botonCambiar(dia.dia, e))));
  const grupos = [...new Set(dia.ejercicios.map((e) => e.grupo_muscular))];
  const entrenar = el('button', { type: 'button', class: `boton ${dia.dia === hoy ? 'primario' : 'secundario'} compacto ancho dia-entrenar` },
    icono('reproducir'), 'Entrenar este día');
  entrenar.addEventListener('click', () => iniciarEntreno(dia));
  return el('article', { class: dia.dia === hoy ? 'dia hoy' : 'dia', id: `dia-${dia.dia}` },
    el('div', { class: 'dia-titulo' },
      el('div', {},
        el('h3', {}, etiqueta(dia.dia)),
        el('span', { class: 'dia-meta' }, `${plural(dia.ejercicios.length, 'ejercicio', 'ejercicios')} · ` +
          `${plural(totalSeries(dia), 'serie', 'series')}`),
        el('div', { class: 'dia-grupos' }, grupos.map((g) => el('span', { class: `grupo g-${g}` }, etiqueta(g))))),
      dia.dia === hoy ? el('span', { class: 'insignia' }, 'Hoy') : ''), lista, entrenar);
}

/** Franja L–D (entreno / descanso / hoy) y totales de la semana. */
function resumenSemana(dias, hoy) {
  const porDia = new Map(dias.map((d) => [d.dia, d]));
  const tira = el('div', { class: 'semana', role: 'group', 'aria-label': 'Tu semana' }, DIAS_SEMANA.map((dia) => {
    const sesion = porDia.get(dia);
    const clase = ['dia-chip', sesion ? 'entrena' : 'descanso', dia === hoy ? 'hoy' : ''].join(' ').trim();
    const descripcion = `${etiqueta(dia)}: ${sesion ? plural(sesion.ejercicios.length, 'ejercicio', 'ejercicios') : 'descanso'}`;
    const contenido = [el('span', { class: 'dia-letra' }, LETRAS_DIA[dia]),
      el('span', { class: 'dia-estado' }, sesion ? String(sesion.ejercicios.length) : '·')];
    if (!sesion) return el('span', { class: clase, title: descripcion, 'aria-label': descripcion }, contenido);
    const boton = el('button', { type: 'button', class: clase, title: descripcion, 'aria-label': descripcion }, contenido);
    boton.addEventListener('click', () => $(`#dia-${dia}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
    return boton;
  }));
  const dato = (valor, rotulo) => el('div', {}, el('b', {}, String(valor)), el('span', {}, rotulo));
  const ejercicios = dias.reduce((suma, d) => suma + d.ejercicios.length, 0);
  const series = dias.reduce((suma, d) => suma + totalSeries(d), 0);
  return [tira, el('div', { class: 'semana-datos' },
    dato(dias.length, dias.length === 1 ? 'día de entreno' : 'días de entreno'),
    dato(ejercicios, 'ejercicios'), dato(series, 'series totales'))];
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
    const hoy = diaDeHoy();
    const contenido = $('#rutina-contenido');
    $('#boton-generar').textContent = dias.length ? 'Regenerar mi rutina' : 'Generar mi rutina';
    $('#rutina-semana').hidden = !dias.length;
    $('#rutina-semana').replaceChildren(...(dias.length ? resumenSemana(dias, hoy) : []));
    if (!dias.length) {
      contenido.replaceChildren(el('div', { class: 'vacio' }, iconoCalendario(),
        el('p', {}, 'Aún no tienes una rutina. Pulsa «Generar mi rutina» para crear una con tu nivel, objetivo, días y equipo.')));
      return;
    }
    contenido.replaceChildren(...dias.map((d) => tarjetaDia(d, hoy)));
    pintarDescarga();
    pintarHistorial();
  } catch (error) { manejarError(error); }
}

async function generarRutina() {
  const nueva = await conBoton($('#boton-generar'), () => api('/rutina/generar', { metodo: 'POST' }));
  if (nueva) { avisar('Rutina generada y guardada.'); cargarRutina(); mostrarHoy(); }
}

// ---------------------------------------------------------------------- progreso
const ICONOS_ESTADISTICA = {
  registros: 'M8 4h8M8 4a2 2 0 0 0-2 2v13a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1V6a2 2 0 0 0-2-2M9 10h6M9 14h4',
  entrenos: 'M6.5 6.5v11M17.5 6.5v11M3.5 9v6M20.5 9v6M6.5 12h11',
  peso: 'M4 19V5M4 19h16M7.5 15l4-4.5 3 3L20 7',
  bascula: 'M5 20h14a1 1 0 0 0 1-1.1l-1.4-9.2A2 2 0 0 0 16.6 8H7.4a2 2 0 0 0-2 1.7L4 18.9A1 1 0 0 0 5 20ZM12 12l2-2M9.5 8a2.5 2.5 0 0 1 5 0',
};

/** ¿La variación de peso va a favor del objetivo del socio? → 'bien' / 'alerta' / ''. */
function tonoVariacion(variacion, objetivo) {
  if (variacion == null || variacion === 0 || objetivo === 'mantenimiento') return '';
  const aFavor = objetivo === 'ganar_musculo' ? variacion > 0 : variacion < 0;
  return aFavor ? 'bien' : 'alerta';
}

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
  const actual = r.registros[0]?.peso_kg ?? estado.socio.peso_kg;
  $('#prog-resumen').replaceChildren(
    estadistica(`${actual.toFixed(1)} kg`, r.registros.length ? 'Peso actual' : 'Peso del perfil', 'bascula'),
    estadistica(variacion, 'Variación de peso', 'peso', tonoVariacion(v, estado.socio.objetivo)),
    estadistica(r.entrenamientos_completados, 'Entrenos completados', 'entrenos'),
    estadistica(r.total_registros, 'Días registrados', 'registros'));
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
    const dibujo = svg('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' });
    dibujo.append(svg('path', { d: ICONOS_ESTADISTICA.peso }));
    contenedor.replaceChildren(el('div', { class: 'vacio compacto' }, dibujo,
      el('p', {}, puntos.length
        ? 'Registra un día más y aquí verás la curva de tu peso.'
        : 'Registra tu peso y aquí verás cómo evoluciona semana a semana.')));
    return;
  }
  const ancho = 560, alto = 190, margen = { x: 40, arriba: 14, abajo: 24 };
  const pesos = puntos.map((p) => p.peso_kg);
  const minimo = Math.min(...pesos) - 0.5, maximo = Math.max(...pesos) + 0.5;
  const x = (i) => margen.x + (i * (ancho - margen.x - 10)) / (puntos.length - 1);
  const y = (peso) => margen.arriba + ((maximo - peso) * (alto - margen.arriba - margen.abajo)) / (maximo - minimo);
  const grafico = svg('svg', { viewBox: `0 0 ${ancho} ${alto}`, 'aria-hidden': 'true' });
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
  $('#prog-tabla').hidden = registros.length === 0;
  $('#prog-tabla tbody').replaceChildren(...registros.map((r) => el('tr', {},
    el('td', {}, r.fecha), el('td', {}, `${r.peso_kg.toFixed(1)} kg`),
    el('td', { class: r.entrenamiento_completado ? 'si' : 'no' }, r.entrenamiento_completado ? [icono('hecho'), ' Sí'] : 'No'),
    el('td', { class: 'notas' }, r.notas ?? ''))));
}

const DIAS_HISTORIAL = 120; // suficiente para el calendario de 12 semanas y las rachas
const DIAS_VISIBLES = 30; // gráfico e historial

async function cargarProgreso() {
  try {
    const datos = await api(`/progreso?limite=${DIAS_HISTORIAL}`);
    const recientes = datos.registros.slice(0, DIAS_VISIBLES);
    resumenProgreso({ ...datos, registros: recientes });
    graficoPeso(recientes);
    tablaProgreso(recientes);
    pintarLogros(datos.registros);
    pintarFuerza();
    pintarMetas();
    pintarMedidasYFotos();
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
    mostrarHoy();
  }
}

// ------------------------------------------------------------------------ perfil
function marcarChips(contenedor, valores) {
  for (const casilla of $$('input', contenedor)) casilla.checked = valores.includes(casilla.value);
}

function abrirPerfil() {
  const s = estado.socio;
  $('#perfil-nombre').value = s.nombre;
  $('#perfil-sexo').value = s.sexo;
  $('#perfil-edad').value = s.edad;
  $('#perfil-peso').value = s.peso_kg;
  $('#perfil-altura').value = s.altura_cm;
  $('#perfil-nivel').value = s.nivel;
  $('#perfil-objetivo').value = s.objetivo;
  marcarChips($('#perfil-dias'), s.dias_disponibles);
  marcarChips($('#perfil-equipo'), s.equipo);
  pintarTelegram();
  abrirDialogo($('#dialogo-perfil'));
}

function datosPerfil() {
  const datos = {
    nombre: $('#perfil-nombre').value.trim(),
    sexo: $('#perfil-sexo').value,
    edad: Number($('#perfil-edad').value),
    peso_kg: Number($('#perfil-peso').value),
    altura_cm: Number($('#perfil-altura').value),
    nivel: $('#perfil-nivel').value,
    objetivo: $('#perfil-objetivo').value,
    dias_disponibles: marcados($('#perfil-dias')),
    equipo: marcados($('#perfil-equipo')),
  };
  return datos;
}

async function guardarPerfil() {
  const boton = $('#form-perfil button[type=submit]');
  const r = await conBoton(boton, () => api('/perfil', { metodo: 'PUT', cuerpo: datosPerfil() }));
  if (!r) return;
  estado.socio = r.socio;
  $('#usuario-nombre').textContent = r.socio.nombre;
  $('#usuario-avatar').textContent = iniciales(r.socio.nombre);
  $('#dialogo-perfil').close();
  avisar(r.rutina_regenerada ? 'Perfil guardado. Recalculamos tu rutina con tus nuevos datos.' : 'Perfil guardado.');
  const activo = $('.pestanas button[aria-selected="true"]')?.dataset.panel ?? 'chat';
  if (activo !== 'chat') cambiarPanel(activo);
  mostrarHoy();
}

function manejarError(error) {
  if (error.estado === 401) { mostrarAcceso(); avisar('Tu sesión expiró. Entra de nuevo.', true); }
  else avisar(error.message, true);
}

// ------------------------------------------------------------------- arranque
function conectarEventos() {
  for (const boton of $$('.segmento button')) boton.addEventListener('click', () => cambiarModo(boton.dataset.modo));
  for (const boton of $$('.pestanas button')) boton.addEventListener('click', () => cambiarPanel(boton.dataset.panel));
  $('.pestanas').addEventListener('keydown', (e) => {
    const paso = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!paso) return;
    const botones = $$('.pestanas button');
    const siguiente = botones[(botones.indexOf(document.activeElement) + paso + botones.length) % botones.length];
    cambiarPanel(siguiente.dataset.panel);
    siguiente.focus();
  });
  $('#form-entrar').addEventListener('submit', (e) => {
    e.preventDefault();
    conBoton($('#form-entrar button'), async () => {
      await iniciarSesion('/entrar', { correo: $('#entrar-correo').value.trim(), clave: $('#entrar-clave').value });
      $('#entrar-clave').value = '';
    });
  });
  $('#form-registro').addEventListener('submit', (e) => {
    e.preventDefault();
    conBoton($('#form-registro button[type=submit]'), () => (estado.google
      ? iniciarSesion('/google/completar', datosRegistro())
      : iniciarSesion('/registro', { ...datosRegistro(), correo: $('#reg-correo').value.trim(), clave: $('#reg-clave').value })));
  });
  $('#boton-salir').addEventListener('click', async () => {
    try { await api('/salir', { metodo: 'POST' }); } finally { mostrarAcceso(); }
  });
  $('#boton-generar').addEventListener('click', generarRutina);
  $('#boton-perfil').addEventListener('click', abrirPerfil);
  $('#form-perfil').addEventListener('submit', (e) => { e.preventDefault(); guardarPerfil(); });
  $('#form-progreso').addEventListener('submit', (e) => { e.preventDefault(); guardarProgreso(); });
  $('#form-chat').addEventListener('submit', (e) => { e.preventDefault(); enviarMensaje($('#entrada-chat').value); });
  $('#entrada-chat').addEventListener('input', ajustarAltura);
  $('#entrada-chat').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); enviarMensaje(e.target.value); }
  });
  for (const chip of $$('.chip-sugerencia')) chip.addEventListener('click', () => enviarMensaje(chip.dataset.texto));
}

const AVISOS_GOOGLE = {
  '#google-error': 'No se pudo entrar con Google. Inténtalo de nuevo.',
  '#google-correo-usado': 'Ya tienes una cuenta con ese correo: entra con tu contraseña.',
};

/** Estado del botón de Google y, si Google acaba de identificar a alguien nuevo, completar perfil. */
async function prepararGoogle() {
  let datos;
  try { datos = await api('/google/estado'); } catch { return; }
  $('#google-nota').hidden = datos.activo;
  if (!datos.activo) {
    $('#boton-google').removeAttribute('href');
    $('#boton-google').setAttribute('aria-disabled', 'true');
  }
  if (AVISOS_GOOGLE[location.hash]) avisar(AVISOS_GOOGLE[location.hash], true);
  if (!datos.pendiente) return;
  estado.google = datos.pendiente;
  cambiarModo('registro');
  $('.segmento').hidden = true;
  $('#reg-credenciales').hidden = true;
  $$('.solo-google').forEach((n) => { n.hidden = true; });
  $('#reg-nombre').value = datos.pendiente.nombre;
  $('#reg-intro').textContent = `Entraste como ${datos.pendiente.correo}. Completa tu perfil para terminar.`;
}

async function iniciar() {
  conectarEventos();
  try {
    estado.opciones = await api('/opciones');
    llenarSelect($('#reg-nivel'), estado.opciones.niveles);
    llenarSelect($('#reg-objetivo'), estado.opciones.objetivos);
    crearChips($('#reg-dias'), 'dias', estado.opciones.dias);
    crearChips($('#reg-equipo'), 'equipo', estado.opciones.equipo.filter((e) => e !== 'peso_corporal'));
    llenarSelect($('#perfil-nivel'), estado.opciones.niveles);
    llenarSelect($('#perfil-objetivo'), estado.opciones.objetivos);
    crearChips($('#perfil-dias'), 'perfil-dias', estado.opciones.dias);
    crearChips($('#perfil-equipo'), 'perfil-equipo', estado.opciones.equipo.filter((e) => e !== 'peso_corporal'));
    mostrarApp(await api('/yo'));
  } catch (error) {
    mostrarAcceso();
    await prepararGoogle();
    if (location.hash === '#registro') cambiarModo('registro'); // «Crear mi cuenta» desde la landing
    if (error.estado && error.estado !== 401) avisar(error.message, true);
  }
}

document.addEventListener('DOMContentLoaded', iniciar);
