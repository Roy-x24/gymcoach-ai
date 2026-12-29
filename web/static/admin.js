'use strict';
/* GymCoach AI – panel de administración. Autónomo: no comparte código con app.js.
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

/** Ícono de `iconos.svg`. Siempre decorativo: el texto o el `aria-label` va aparte. */
function icono(nombre) {
  const dibujo = svg('svg', { class: 'icono', 'aria-hidden': 'true' });
  dibujo.append(svg('use', { href: `/static/iconos.svg#${nombre}` }));
  return dibujo;
}

const ETIQUETAS = { activo: 'Activo', en_riesgo: 'En riesgo', inactivo: 'Inactivo', nuevo: 'Sin entrenos', miercoles: 'Miércoles', sabado: 'Sábado',
  perder_grasa: 'Perder grasa', ganar_musculo: 'Ganar músculo' };
const etiqueta = (v) => ETIQUETAS[v] ?? (String(v).charAt(0).toUpperCase() + String(v).slice(1).replace(/_/g, ' '));
const DIAS = ['lunes', 'martes', 'miercoles', 'jueves', 'viernes', 'sabado', 'domingo'];
const estado = { yo: null, roles: [], seccion: null, socios: [], filtro: 'todos', busqueda: '', orden: 'atencion' };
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
  const cabeceras = { 'X-Requested-With': 'gymcoach', ...cabeceraDemo() };
  if (cuerpo !== undefined) cabeceras['Content-Type'] = 'application/json';
  const r = await fetch(`/api${ruta}`, { method: metodo, credentials: 'same-origin', headers: cabeceras, body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo) });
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
  reparto($('#admin-objetivos'), r.por_objetivo, r.total);
  reparto($('#admin-niveles'), r.por_nivel, r.total);
}

function reparto(lista, conteos, total) {
  lista.replaceChildren(...Object.entries(conteos).sort((a, b) => b[1] - a[1]).map(([clave, n]) => {
    const medidor = el('progress', { max: String(total || 1), value: String(n), 'aria-label': etiqueta(clave) });
    return el('li', {}, el('span', {}, etiqueta(clave)), medidor, el('b', {}, n));
  }));
}

function pintarAtencion() {
  const pendientes = estado.socios.filter((s) => s.estado === 'inactivo' || s.estado === 'en_riesgo').slice(0, 5);
  $('#admin-atencion').replaceChildren(...(pendientes.length ? pendientes.map((s) => {
    const boton = el('button', { type: 'button' }, el('b', {}, s.nombre), ` · ${s.dias_sin_entrenar} días sin entrenar`);
    boton.addEventListener('click', () => abrirDetalle(s.id));
    return el('li', {}, pastilla(s.estado), boton);
  }) : [el('li', { class: 'suave' }, 'Nadie lleva más de una semana sin entrenar.')]));
}

const ORDENES = {
  atencion: null, // el servidor ya los envía así
  nombre: (a, b) => a.nombre.localeCompare(b.nombre, 'es'),
  adherencia: (a, b) => (b.adherencia_pct ?? -1) - (a.adherencia_pct ?? -1),
  racha: (a, b) => b.racha - a.racha,
};

function visibles() {
  const texto = estado.busqueda.trim().toLowerCase();
  const filas = estado.socios.filter((s) => (estado.filtro === 'todos' || s.estado === estado.filtro)
    && s.nombre.toLowerCase().includes(texto));
  return ORDENES[estado.orden] ? filas.sort(ORDENES[estado.orden]) : filas;
}

function exportar() {
  // La genera el servidor: así el permiso «socios.exportar» se comprueba de verdad.
  location.assign('/api/admin/socios.csv');
}

function graficaPeso(registros) {
  const puntos = [...registros].reverse();
  if (puntos.length < 2) return el('p', { class: 'suave' }, 'Con dos registros o más verás la evolución.');
  const pesos = puntos.map((r) => r.peso_kg);
  const min = Math.min(...pesos);
  const rango = Math.max(...pesos) - min || 1;
  const linea = puntos.map((r, i) => `${8 + (i * 384) / (puntos.length - 1)},${78 - ((r.peso_kg - min) * 62) / rango}`).join(' ');
  const dibujo = svg('svg', { viewBox: '0 0 400 100', class: 'grafica-peso', role: 'img', 'aria-label': `Peso de ${pesos[0]} a ${pesos.at(-1)} kg` });
  dibujo.append(svg('polyline', { points: linea }),
    svg('text', { x: 8, y: 96 }, `${puntos[0].fecha}: ${pesos[0]} kg`),
    svg('text', { x: 392, y: 96, 'text-anchor': 'end' }, `${puntos.at(-1).fecha}: ${pesos.at(-1)} kg`));
  return dibujo;
}

function pastilla(estadoSocio) {
  return el('span', { class: `estado estado-${estadoSocio}` }, etiqueta(estadoSocio));
}

function pintarTabla() {
  const filas = visibles();
  $('#admin-vacio').hidden = filas.length > 0;
  $('#admin-tabla').hidden = filas.length === 0;
  $('#admin-tabla tbody').replaceChildren(...filas.map((s) => {
    const fila = el('tr', { class: 'fila-socio' },
      el('td', {}, el('button', { type: 'button', class: 'enlace-ficha' }, el('b', {}, s.nombre)), el('small', { class: 'sub' }, `#${s.id} · ${etiqueta(s.nivel)} · ${etiqueta(s.objetivo)}`)),
      el('td', {}, pastilla(s.estado)),
      el('td', {}, s.ultimo_entreno ? `${s.ultimo_entreno} (hace ${s.dias_sin_entrenar} d)` : '—'),
      el('td', {}, String(s.entrenos_7d)),
      el('td', {}, s.adherencia_pct === null ? '—' : `${s.adherencia_pct} %`),
      el('td', {}, `${s.racha} ${s.racha === 1 ? 'día' : 'días'}`),
      el('td', {}, `${s.peso_kg.toFixed(1)} kg${s.variacion_peso_kg ? ` (${s.variacion_peso_kg > 0 ? '+' : ''}${s.variacion_peso_kg})` : ''}`));
    const abrir = () => abrirDetalle(s.id);
    fila.addEventListener('click', abrir);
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
  try { d = await api(`/admin/socios/${id}`); } catch (e) { avisar(e.message, true); return; }
  const p = d.perfil;
  $('#detalle-titulo').textContent = p.nombre;
  $('#detalle-sub').textContent = `${p.edad} años · ${p.altura_cm} cm · ${etiqueta(p.nivel)} · ${etiqueta(p.objetivo)}`;
  const f = d.fila;
  $('#detalle-cuerpo').replaceChildren(
    el('div', { class: 'detalle-datos' }, pastilla(f.estado),
      el('span', {}, `Adherencia: ${f.adherencia_pct === null ? '—' : `${f.adherencia_pct} %`}`), el('span', {}, `Racha: ${f.racha}`),
      el('span', {}, `Telegram: ${f.telegram ? 'vinculado' : 'no'}`)),
    el('h4', {}, 'Evolución del peso'),
    graficaPeso(d.registros),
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
        el('td', {}, r.entrenamiento_completado ? 'Sí' : 'No')))))) : el('p', { class: 'suave' }, 'Sin registros.'));
  const acciones = el('div', { class: 'detalle-acciones' });
  if (puede('socios.editar')) {
    acciones.append(boton('Editar perfil', () => editarSocio(d.perfil)),
      boton('Regenerar rutina', () => confirmar(`¿Sustituir la rutina de ${p.nombre}?`, async () => {
        await api(`/admin/socios/${id}/rutina`, { metodo: 'POST' });
        avisar('Rutina regenerada.');
        abrirDetalle(id);
      })));
  }
  if (puede('socios.eliminar') && id !== estado.yo.socio_id) {
    acciones.append(boton('Eliminar socio', () => confirmar(
      `¿Eliminar a ${p.nombre} y TODOS sus datos? No se puede deshacer.`, async () => {
        await api(`/admin/socios/${id}`, { metodo: 'DELETE' });
        $('#admin-detalle').close();
        avisar('Socio eliminado.');
        await cargarSocios();
      }), 'peligro'));
  }
  $('#detalle-cuerpo').append(acciones);
  accionesGimnasio(id, p.nombre, acciones).catch((e) => avisar(e.message, true));
  const dialogo = $('#admin-detalle');
  if (!dialogo.open) dialogo.showModal();
}

// --------------------------------------------------------------- permisos y formularios
const puede = (permiso) => estado.yo?.permisos.includes(permiso);

function boton(texto, accion, tono = 'secundario') {
  const b = el('button', { type: 'button', class: `boton ${tono} compacto` }, texto);
  b.addEventListener('click', accion);
  return b;
}

/** Formulario en ventana modal. `guardar` recibe el FormData; si falla, se queda abierta. */
function formulario(titulo, campos, textoEnviar, guardar, tono = 'primario') {
  const dialogo = $('#admin-formulario');
  const form = $('#formulario-cuerpo');
  $('#formulario-titulo').textContent = titulo;
  const enviar = el('button', { type: 'submit', class: `boton ${tono} ancho` }, textoEnviar);
  form.replaceChildren(...campos, enviar);
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (!form.reportValidity()) return;
    enviar.disabled = true;
    try { await guardar(new FormData(form)); dialogo.close(); }
    catch (error) { avisar(error.message, true); }
    finally { enviar.disabled = false; }
  };
  if (!dialogo.open) dialogo.showModal();
}

const confirmar = (pregunta, accion) => formulario('Confirmar', [el('p', {}, pregunta)], 'Sí, continuar', accion, 'peligro');

const campo = (texto, control) => el('label', { class: 'campo' }, el('span', {}, texto), control);
const entrada = (name, atributos = {}) => el('input', { name, required: true, ...atributos });

function selector(name, opciones, valor) {
  return el('select', { name }, opciones.map((o) => el('option', { value: o, selected: o === valor }, etiqueta(o))));
}

function casillas(name, pares, marcadas) {
  return el('div', { class: 'casillas' }, pares.map(([valor, texto, apagada]) => el('label', {},
    el('input', { type: 'checkbox', name, value: valor, checked: marcadas.includes(valor), disabled: apagada }), ` ${texto}`)));
}

function camposPerfil(p, opciones) {
  return [
    campo('Nombre', entrada('nombre', { value: p.nombre ?? '', maxlength: 80 })),
    campo('Edad', entrada('edad', { type: 'number', min: 14, max: 90, value: p.edad ?? '' })),
    campo('Peso (kg)', entrada('peso_kg', { type: 'number', min: 30, max: 300, step: '0.1', value: p.peso_kg ?? '' })),
    campo('Altura (cm)', entrada('altura_cm', { type: 'number', min: 120, max: 230, value: p.altura_cm ?? '' })),
    campo('Sexo', selector('sexo', ['no_indicar', 'hombre', 'mujer'], p.sexo ?? 'no_indicar')),
    campo('Nivel', selector('nivel', opciones.niveles, p.nivel)),
    campo('Objetivo', selector('objetivo', opciones.objetivos, p.objetivo)),
    el('fieldset', {}, el('legend', {}, 'Días'), casillas('dias', opciones.dias.map((d) => [d, etiqueta(d)]), p.dias_disponibles ?? ['lunes'])),
    el('fieldset', {}, el('legend', {}, 'Equipo'), casillas('equipo', opciones.equipo.map((e) => [e, etiqueta(e)]), p.equipo ?? ['peso_corporal'])),
  ];
}

function leerPerfil(datos) {
  return {
    nombre: datos.get('nombre'), edad: Number(datos.get('edad')), peso_kg: Number(datos.get('peso_kg')),
    altura_cm: Number(datos.get('altura_cm')), sexo: datos.get('sexo'), nivel: datos.get('nivel'),
    objetivo: datos.get('objetivo'), dias_disponibles: datos.getAll('dias'), equipo: datos.getAll('equipo'),
  };
}

async function editarSocio(perfil) {
  try {
    formulario(`Editar a ${perfil.nombre}`, camposPerfil(perfil, await api('/opciones')), 'Guardar', async (datos) => {
      await api(`/admin/socios/${perfil.id}`, { metodo: 'PUT', cuerpo: leerPerfil(datos) });
      avisar('Perfil guardado.');
      await cargarSocios();
      abrirDetalle(perfil.id);
    });
  } catch (error) { avisar(error.message, true); }
}

// ------------------------------------------------------------------ usuarios
async function pintarUsuarios() {
  const [{ usuarios }, { roles }] = await Promise.all([api('/admin/usuarios'), api('/admin/roles')]);
  estado.roles = roles;
  const nombres = roles.map((r) => r.nombre);
  $('#tabla-usuarios tbody').replaceChildren(...usuarios.map((u) => {
    const propio = u.socio_id === estado.yo.socio_id;
    let rol = el('span', { class: 'suave' }, 'Sin cuenta');
    if (u.rol) {
      rol = selector('rol', nombres, u.rol);
      rol.disabled = propio;
      rol.setAttribute('aria-label', `Rol de ${u.nombre}`);
      rol.addEventListener('change', async () => {
        try {
          await api(`/admin/usuarios/${u.socio_id}/rol`, { metodo: 'PUT', cuerpo: { rol: rol.value } });
          avisar(`${u.nombre} ahora es ${etiqueta(rol.value)}.`);
        } catch (error) { avisar(error.message, true); }
        pintarUsuarios().catch(fallo);
      });
    }
    const acceso = [u.google && 'Google', u.con_clave && 'Contraseña'].filter(Boolean).join(' y ') || 'Ninguno';
    return el('tr', {},
      el('td', {}, el('b', {}, u.nombre), el('small', { class: 'sub' }, `#${u.socio_id} · ${u.correo ?? 'sin correo'}${propio ? ' · tú' : ''}`)),
      el('td', {}, acceso), el('td', {}, rol),
      el('td', {}, propio ? '' : boton(u.correo ? 'Cambiar clave' : 'Dar acceso', () => darAcceso(u))));
  }));
}

function darAcceso(u) {
  const campos = [campo('Contraseña nueva (mín. 8)', entrada('clave', { type: 'password', minlength: 8, maxlength: 128, autocomplete: 'new-password' }))];
  if (!u.correo) campos.unshift(campo('Correo', entrada('correo', { type: 'email', maxlength: 254 })));
  formulario(`Acceso de ${u.nombre}`, campos, 'Guardar', async (datos) => {
    await api(`/admin/usuarios/${u.socio_id}/acceso`, { metodo: 'PUT', cuerpo: { clave: datos.get('clave'), correo: datos.get('correo') || null } });
    avisar('Acceso actualizado.');
    await pintarUsuarios();
  });
}

async function nuevoUsuario() {
  try {
    const campos = [
      campo('Correo', entrada('correo', { type: 'email', maxlength: 254 })),
      campo('Contraseña (mín. 8)', entrada('clave', { type: 'password', minlength: 8, maxlength: 128, autocomplete: 'new-password' })),
      campo('Rol', selector('rol', estado.roles.map((r) => r.nombre), 'socio')),
      ...camposPerfil({ nivel: 'principiante', objetivo: 'mantenimiento' }, await api('/opciones')),
    ];
    formulario('Nuevo usuario', campos, 'Crear', async (datos) => {
      await api('/admin/usuarios', { metodo: 'POST', cuerpo: { ...leerPerfil(datos), correo: datos.get('correo'), clave: datos.get('clave'), rol: datos.get('rol') } });
      avisar('Usuario creado.');
      await pintarUsuarios();
      await cargarSocios();
    });
  } catch (error) { avisar(error.message, true); }
}

// --------------------------------------------------------------------- roles
async function pintarRoles() {
  const { roles } = await api('/admin/roles');
  estado.roles = roles;
  $('#lista-roles').replaceChildren(...roles.map((r) => el('li', {},
    el('div', {}, el('b', {}, etiqueta(r.nombre)), el('small', { class: 'sub' }, `${r.descripcion || 'Sin descripción'} · ${r.usuarios} usuario(s)`),
      el('div', { class: 'permisos-chips' }, r.permisos.length
        ? r.permisos.map((p) => el('span', { class: 'estado' }, estado.yo.catalogo[p]))
        : el('span', { class: 'suave' }, 'Sin permisos de panel'))),
    el('div', { class: 'detalle-acciones' }, r.fijo ? el('span', { class: 'suave' }, 'Fijo') : [
      boton('Editar', () => editarRol(r)),
      boton('Borrar', () => confirmar(`¿Borrar el rol ${r.nombre}?`, async () => {
        await api(`/admin/roles/${encodeURIComponent(r.nombre)}`, { metodo: 'DELETE' });
        avisar('Rol borrado.');
        await pintarRoles();
      }), 'peligro'),
    ]))));
}

function editarRol(rol) {
  const nuevo = !rol;
  const pares = Object.entries(estado.yo.catalogo).map(([p, texto]) => [p, texto, !puede(p)]);
  formulario(nuevo ? 'Nuevo rol' : `Rol ${rol.nombre}`, [
    ...(nuevo ? [campo('Nombre', entrada('nombre', { minlength: 2, maxlength: 30, placeholder: 'recepcionista' }))] : []),
    campo('Descripción', entrada('descripcion', { required: false, maxlength: 120, value: rol?.descripcion ?? '' })),
    el('fieldset', {}, el('legend', {}, 'Permisos'), casillas('permisos', pares, rol?.permisos ?? ['panel.ver'])),
  ], nuevo ? 'Crear rol' : 'Guardar', async (datos) => {
    const cuerpo = { descripcion: datos.get('descripcion'), permisos: datos.getAll('permisos') };
    if (nuevo) await api('/admin/roles', { metodo: 'POST', cuerpo: { ...cuerpo, nombre: datos.get('nombre') } });
    else await api(`/admin/roles/${encodeURIComponent(rol.nombre)}`, { metodo: 'PUT', cuerpo });
    avisar('Rol guardado.');
    await pintarRoles();
  });
}

async function pintarActividad() {
  const { actividad } = await api('/admin/actividad');
  $('#tabla-actividad tbody').replaceChildren(...(actividad.length
    ? actividad.map((a) => el('tr', {}, el('td', {}, a.fecha.replace('T', ' ')), el('td', {}, a.actor), el('td', {}, a.accion)))
    : [el('tr', {}, el('td', { colspan: 3, class: 'suave' }, 'Todavía no hay actividad.'))]));
}

// ------------------------------------------------------------------ secciones
const SECCIONES = [
  ['resumen', 'Resumen', 'panel.ver', null],
  ['socios', 'Socios', 'socios.ver', null],
  ['usuarios', 'Usuarios', 'usuarios.gestionar', pintarUsuarios],
  ['roles', 'Roles', 'roles.gestionar', pintarRoles],
  ['actividad', 'Actividad', 'roles.gestionar', pintarActividad],
];

function abrirSeccion(id) {
  estado.seccion = id;
  for (const [nombre] of SECCIONES) $(`#sec-${nombre}`).hidden = nombre !== id;
  for (const b of $$('#admin-pestanas button')) b.setAttribute('aria-pressed', String(b.dataset.seccion === id));
  SECCIONES.find((s) => s[0] === id)?.[3]?.().catch(fallo);
}

async function cargarSocios() {
  if (puede('panel.ver')) pintarResumen(await api('/admin/resumen'));
  $('#admin-atencion').parentElement.hidden = !puede('socios.ver');
  if (puede('socios.ver')) {
    estado.socios = (await api('/admin/socios')).socios;
    pintarTabla();
    pintarAtencion();
  }
}

async function cargar() {
  try {
    estado.yo = await api('/admin/yo');
    $('#admin-quien').textContent = `${estado.yo.nombre} · rol ${etiqueta(estado.yo.rol)}`;
    if ($('#abrir-demo')) $('#abrir-demo').hidden = estado.yo.rol !== 'admin';
    $('#admin-exportar').hidden = !puede('socios.exportar');
    const permitidas = SECCIONES.filter((s) => puede(s[2]));
    $('#admin-pestanas').replaceChildren(...permitidas.map(([id, texto]) => {
      const b = el('button', { type: 'button', 'data-seccion': id }, texto);
      b.addEventListener('click', () => abrirSeccion(id));
      return b;
    }));
    await cargarSocios();
    $('#admin-vista').hidden = false;
    abrirSeccion(permitidas.some((s) => s[0] === estado.seccion) ? estado.seccion : permitidas[0]?.[0]);
  } catch (e) { fallo(e); }
}

// Sin sesión se vuelve al login único; sin permiso se explica por qué.
function fallo(error) {
  if (error.estado === 401) { location.assign('/app'); return; }
  if (error.estado === 403) { $('#admin-vista').hidden = true; $('#admin-acceso').hidden = false; return; }
  $('#admin-vista').hidden = false;
  avisar(error.message, true);
}

function iniciar() {
  for (const d of $$('dialog')) {
    for (const b of $$('[data-cerrar]', d)) b.addEventListener('click', () => d.close());
    d.addEventListener('click', (e) => { if (e.target === d) d.close(); });
  }
  $('#admin-salir').addEventListener('click', async () => { try { await api('/salir', { metodo: 'POST' }); } finally { location.assign('/app'); } });
  $('#admin-recargar').addEventListener('click', cargar);
  $('#admin-buscar').addEventListener('input', (e) => { estado.busqueda = e.target.value; pintarTabla(); });
  $('#admin-orden').addEventListener('change', (e) => { estado.orden = e.target.value; pintarTabla(); });
  $('#admin-exportar').addEventListener('click', exportar);
  $('#usuario-nuevo').addEventListener('click', nuevoUsuario);
  $('#rol-nuevo').addEventListener('click', () => editarRol(null));
  cargar();
}

document.addEventListener('DOMContentLoaded', iniciar);
