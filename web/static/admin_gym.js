'use strict';
// Panel: asistencia, clases, membresías, mensajes y rutina a medida. Usa base.js y admin.js.

const MEMBRESIA = { sin: 'Sin membresía', al_dia: 'Al día', vencida: 'Vencida' };
const MAX_COINCIDENCIAS = 6;
const pastillaMembresia = (m) => el('span', { class: `estado estado-${m}` }, MEMBRESIA[m]);
const vacia = (texto) => [el('li', { class: 'suave' }, texto)];

// ------------------------------------------------------------ detalle de un socio
/** Añade al detalle de un socio la información y las acciones del gimnasio. */
async function accionesGimnasio(id, nombre, acciones) {
  const d = await api(`/admin/socios/${id}/gimnasio`);
  const m = d.membresia;
  $('#detalle-cuerpo').append(el('h4', {}, 'Membresía'),
    el('p', {}, pastillaMembresia(m.estado), m.hasta ? ` Plan ${m.plan}, ${textoVence(m.dias)} (${fechaCorta(m.hasta)})` : ''),
    d.pagos.length ? el('ul', { class: 'detalle-rutina' }, d.pagos.map((p) => el('li', {},
      `${p.plan}: ${p.monto.toFixed(2)}, del ${fechaCorta(p.desde)} al ${fechaCorta(p.hasta)}. Lo registró ${p.registrado_por}.`))) : '');
  if (puede('mensajes.enviar')) {
    $('#detalle-cuerpo').append(el('h4', {}, 'Mensajes'), hilo(d.mensajes.slice(0, 5), (x) => !x.del_socio, 'Aún no hay mensajes.'));
    acciones.append(boton('Escribir mensaje', () => abrirConversacion(id, () => abrirDetalle(id))));
  }
  if (puede('rutinas.asignar')) acciones.append(boton('Asignar rutina', () => asignarRutina(id, nombre)));
  if (puede('pagos.gestionar')) acciones.append(boton('Registrar pago', () => registrarPago(id, nombre, () => abrirDetalle(id))));
}

function registrarPago(id, nombre, despues) {
  formulario(`Pago de ${nombre}`, [
    campo('Plan', entrada('plan', { minlength: 2, maxlength: 60, value: 'Mensual' })),
    campo('Monto', entrada('monto', { type: 'number', min: 0, max: 100000, step: '0.01' })),
    campo('Meses', entrada('meses', { type: 'number', min: 1, max: 12, value: 1 })),
  ], 'Registrar pago', async (datos) => {
    await api(`/admin/socios/${id}/pagos`, { metodo: 'POST', cuerpo: { plan: datos.get('plan'), monto: Number(datos.get('monto')), meses: Number(datos.get('meses')) } });
    avisar('Pago registrado.');
    await despues();
  });
}

/** Formulario con una lista de ejercicios por cada día disponible del socio. */
async function asignarRutina(id, nombre) {
  let datos;
  try { datos = await api(`/admin/socios/${id}/ejercicios`); } catch (error) { avisar(error.message, true); return; }
  const actual = (await api(`/admin/socios/${id}`)).rutina;
  const bloques = datos.dias.map((dia) => {
    const elegidos = (actual.find((r) => r.dia === dia)?.ejercicios ?? []).map((e) => String(e.ejercicio_id));
    return el('details', {}, el('summary', {}, `${etiqueta(dia)} (${plural(elegidos.length, 'ejercicio', 'ejercicios')})`),
      casillas(`dia-${dia}`, datos.ejercicios.map((e) => [String(e.id), `${e.nombre} (${etiqueta(e.grupo_muscular).toLowerCase()})`]), elegidos));
  });
  const campos = [
    el('p', { class: 'suave' }, 'Marca los ejercicios de cada día. Los días sin marcar quedan de descanso.'),
    ...bloques,
    campo('Series', entrada('series', { type: 'number', min: 1, max: 6, value: 3 })),
    campo('Repeticiones (o segundos)', entrada('repeticiones', { type: 'number', min: 1, max: 100, value: 12 })),
  ];
  formulario(`Rutina de ${nombre}`, campos, 'Guardar rutina', async (form) => {
    const series = Number(form.get('series'));
    const repeticiones = Number(form.get('repeticiones'));
    const dias = datos.dias
      .map((dia) => ({ dia, ejercicios: form.getAll(`dia-${dia}`).map((e) => ({ ejercicio_id: Number(e), series, repeticiones })) }))
      .filter((d) => d.ejercicios.length);
    if (!dias.length) throw new Error('Marca al menos un ejercicio.');
    await api(`/admin/socios/${id}/rutina`, { metodo: 'PUT', cuerpo: { dias } });
    avisar('Rutina asignada.');
    abrirDetalle(id);
  });
}

// ---------------------------------------------------------------------- clases
async function pintarClases() {
  const { clases } = await api('/admin/clases');
  $('#lista-clases').replaceChildren(...(clases.length ? clases.map((c) => el('li', {}, bloqueFecha(c.inicio),
    el('div', { class: 'agenda-texto' }, el('b', {}, c.nombre),
      el('span', {}, `${horaDe(c.inicio)}. ${c.ocupados} de ${plural(c.cupo, 'lugar ocupado', 'lugares ocupados')}${c.en_espera ? `, ${c.en_espera} en espera` : ''}`),
      el('span', {}, c.inscritos.length ? c.inscritos.join(', ') : 'Sin inscritos')),
    boton('Borrar', () => confirmar(`¿Borrar la clase «${c.nombre}» del ${fechaHora(c.inicio)}?`, async () => {
      await api(`/admin/clases/${c.id}`, { metodo: 'DELETE' });
      avisar('Clase borrada.');
      await pintarClases();
    }), 'peligro', `Borrar ${c.nombre}, ${fechaHora(c.inicio)}`)))
    : vacia('No hay clases programadas. Crea la primera con «Nueva clase».')));
}

function nuevaClase() {
  formulario('Nueva clase', [
    campo('Nombre', entrada('nombre', { minlength: 2, maxlength: 60, placeholder: 'Por ejemplo, ciclismo' })),
    campo('Fecha y hora', entrada('inicio', { type: 'datetime-local' })),
    campo('Cupo', entrada('cupo', { type: 'number', min: 1, max: 100, value: 12 })),
    campo('Cuántas semanas se repite (1 = solo ese día)', entrada('semanas', { type: 'number', min: 1, max: 12, value: 1 })),
  ], 'Crear clase', async (datos) => {
    const semanas = Number(datos.get('semanas'));
    await api('/admin/clases', { metodo: 'POST', cuerpo: { nombre: datos.get('nombre'), inicio: datos.get('inicio'), cupo: Number(datos.get('cupo')), semanas } });
    avisar(semanas > 1 ? `${semanas} clases creadas, una por semana.` : 'Clase creada.');
    await pintarClases();
  });
}

// ------------------------------------------------------------------ asistencia
const asistencia = { socios: [], entradas: [] };

async function pintarAsistencia() {
  const datos = await api('/admin/asistencia');
  Object.assign(asistencia, datos);
  $('#asistencia-titulo').textContent = datos.entradas.length ? `Entradas de hoy (${datos.entradas.length})` : 'Entradas de hoy';
  $('#lista-entradas').replaceChildren(...(datos.entradas.length ? datos.entradas.map((e) => el('li', {},
    el('div', {}, el('b', {}, e.nombre), el('small', {}, `${e.hora}, registró ${e.registrada_por}`)),
    boton('Anular', () => anularEntrada(e), 'secundario', `Anular la entrada de ${e.nombre}`)))
    : vacia('Todavía no entró nadie hoy.')));
  $('#asistencia-afluencia').replaceChildren(...bloqueAfluencia(datos.afluencia));
  pintarCoincidencias();
}

function coincidencias() {
  const texto = sinAcentos($('#asistencia-buscar').value.trim());
  return texto ? asistencia.socios.filter((s) => sinAcentos(s.nombre).includes(texto)) : [];
}

function pintarCoincidencias() {
  const buscando = $('#asistencia-buscar').value.trim();
  const socios = coincidencias();
  const filas = socios.slice(0, MAX_COINCIDENCIAS).map((s) => {
    const entro = asistencia.entradas.find((e) => e.socio_id === s.id);
    return el('li', {}, el('div', {}, el('b', {}, s.nombre), pastillaMembresia(s.membresia)),
      entro ? el('span', { class: 'suave' }, `Entró a las ${entro.hora}`)
        : boton('Registrar entrada', () => registrarEntrada(s), 'primario', `Registrar entrada de ${s.nombre}`));
  });
  if (socios.length > MAX_COINCIDENCIAS) filas.push(...vacia(`Hay ${socios.length - MAX_COINCIDENCIAS} más. Escribe más letras.`));
  $('#asistencia-socios').replaceChildren(...(filas.length ? filas
    : vacia(buscando ? 'Ningún socio se llama así.' : 'Escribe parte del nombre y elige al socio.')));
}

async function registrarEntrada(socio) {
  const resultado = $('#asistencia-resultado');
  try {
    const r = await api('/admin/asistencia', { metodo: 'POST', cuerpo: { socio_id: socio.id } });
    resultado.className = `asistencia-resultado ${r.membresia === 'al_dia' ? 'si' : 'alerta'}`;
    resultado.textContent = `${r.nombre} ${r.nueva ? 'entró' : 'ya había entrado'} a las ${r.hora}. ${
      { sin: 'No tiene membresía registrada.', al_dia: 'Membresía al día.', vencida: 'Su membresía está vencida.' }[r.membresia]}`;
    $('#asistencia-buscar').value = '';
    await pintarAsistencia();
  } catch (error) {
    resultado.className = 'asistencia-resultado error';
    resultado.textContent = error.message;
  }
  $('#asistencia-buscar').focus();
}

async function anularEntrada(entradaHoy) {
  try {
    await api(`/admin/asistencia/${entradaHoy.socio_id}`, { metodo: 'DELETE' });
    $('#asistencia-resultado').textContent = '';
    avisar(`Entrada de ${entradaHoy.nombre} anulada.`);
    await pintarAsistencia();
  } catch (error) { avisar(error.message, true); }
}

$('#asistencia-buscar').addEventListener('input', pintarCoincidencias);
// Con Enter se registra al socio si es el único que coincide.
$('#form-asistencia').addEventListener('submit', (e) => {
  e.preventDefault();
  const socios = coincidencias();
  if (socios.length === 1) registrarEntrada(socios[0]);
});

// ------------------------------------------------------------------ membresías
async function pintarVencimientos() {
  const { vencimientos } = await api('/admin/vencimientos');
  $('#lista-vencimientos').replaceChildren(...(vencimientos.length ? vencimientos.map((v) => el('li', {},
    el('div', {}, el('b', {}, v.nombre), el('small', { class: v.dias < 0 ? 'vencida' : null }, `Su membresía ${textoVence(v.dias)} (${fechaCorta(v.hasta)})`)),
    el('div', { class: 'detalle-acciones' },
      v.avisado ? el('span', { class: 'suave' }, 'Ya le avisaste') : boton('Avisar', async (e) => {
        e.currentTarget.disabled = true;
        try {
          await api(`/admin/socios/${v.socio_id}/vencimiento`, { metodo: 'POST' });
          avisar(`Aviso enviado a ${v.nombre}.`);
        } catch (error) { avisar(error.message, true); }
        pintarVencimientos().catch(fallo);
      }, 'secundario', `Avisar a ${v.nombre}`),
      boton('Registrar pago', () => registrarPago(v.socio_id, v.nombre, pintarVencimientos), 'primario', `Registrar pago de ${v.nombre}`))))
    : vacia('Ninguna membresía está vencida ni vence en los próximos 7 días.')));
}

// -------------------------------------------------------------------- mensajes
function marcarPendientes(conversaciones) {
  const pendientes = conversaciones.reduce((suma, c) => suma + c.sin_leer, 0);
  const pestana = $('#admin-pestanas [data-seccion="mensajes"]');
  $('.globo', pestana)?.remove();
  if (pendientes) pestana.append(el('b', { class: 'globo' }, pendientes, el('span', { class: 'solo-lectores' }, ' sin leer')));
}

async function pintarMensajes() {
  const { conversaciones } = await api('/admin/mensajes');
  marcarPendientes(conversaciones);
  $('#lista-conversaciones').replaceChildren(...(conversaciones.length ? conversaciones.map((c) => {
    const fila = el('button', { type: 'button', class: `linea${c.sin_leer ? ' nuevo' : ''}` },
      el('span', { class: 'linea-texto' }, el('b', {}, c.nombre), el('span', { class: 'recorte' }, c.texto),
        el('small', {}, c.sin_leer ? `${plural(c.sin_leer, 'mensaje', 'mensajes')} sin leer, ${fechaHora(c.fecha)}` : fechaHora(c.fecha))), icono('siguiente'));
    fila.addEventListener('click', () => abrirConversacion(c.socio_id, pintarMensajes));
    return el('li', {}, fila);
  }) : vacia('Aún no hay mensajes. Escribe a un socio desde su ficha o manda un aviso a todos.')));
}

/** Conversación con un socio, con su respuesta. Abrirla marca como leído lo que escribió. */
async function abrirConversacion(id, despues) {
  let datos;
  try { datos = await api(`/admin/socios/${id}/mensajes`); } catch (error) { avisar(error.message, true); return; }
  formulario(datos.nombre, [
    el('div', { class: 'conversacion' }, hilo(datos.mensajes, (m) => !m.del_socio, 'Aún no hay mensajes con este socio.')),
    campo('Tu mensaje', el('textarea', { name: 'texto', required: true, maxlength: 500, rows: 3 })),
  ], 'Enviar mensaje', async (form) => {
    await api(`/admin/socios/${id}/mensajes`, { metodo: 'POST', cuerpo: { texto: form.get('texto') } });
    avisar('Mensaje enviado.');
    await despues();
  });
  const caja = $('.conversacion');
  caja.scrollTop = caja.scrollHeight; // lo más reciente queda a la vista
  if (datos.mensajes.some((m) => m.del_socio && !m.leido)) {
    api(`/admin/socios/${id}/mensajes/leidos`, { metodo: 'POST' }).then(despues).catch(() => {});
  }
}

function avisoATodos() {
  formulario('Aviso a todos los socios', [
    el('p', { class: 'suave' }, 'Cada socio lo verá en sus mensajes. No se puede retirar después de enviarlo.'),
    campo('Aviso', el('textarea', { name: 'texto', required: true, maxlength: 500, rows: 4 })),
  ], 'Enviar a todos', async (form) => {
    const { enviados } = await api('/admin/mensajes', { metodo: 'POST', cuerpo: { texto: form.get('texto') } });
    avisar(`Aviso enviado a ${plural(enviados, 'socio', 'socios')}.`);
    await pintarMensajes();
  });
}
