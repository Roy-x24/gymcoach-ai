'use strict';
// Panel: rutina a medida, mensajes, pagos y clases. Usa las utilidades de admin.js.

const ESTADO_PAGO = { sin: 'sin membresía', al_dia: 'al día', vencida: 'vencida' };

/** Añade al detalle de un socio la información y las acciones del gimnasio. */
async function accionesGimnasio(id, nombre, acciones) {
  const d = await api(`/admin/socios/${id}/gimnasio`);
  const m = d.membresia;
  const cuerpo = $('#detalle-cuerpo');
  cuerpo.append(el('h4', {}, 'Membresía'),
    el('p', {}, `${ESTADO_PAGO[m.estado]}${m.hasta ? ` · ${m.plan} hasta ${m.hasta}` : ''}`),
    el('ul', { class: 'detalle-rutina' }, d.pagos.map((p) => el('li', {}, `${p.plan}: ${p.monto.toFixed(2)} · ${p.desde} a ${p.hasta} · ${p.registrado_por}`))),
    el('h4', {}, 'Mensajes enviados'),
    d.mensajes.length
      ? el('ul', { class: 'detalle-rutina' }, d.mensajes.slice(0, 5).map((x) => el('li', {}, `${x.fecha.replace('T', ' ')} · ${x.autor}: ${x.texto}${x.leido ? ' (leído)' : ''}`)))
      : el('p', { class: 'suave' }, 'Ninguno.'));

  if (puede('rutinas.asignar')) acciones.append(boton('Asignar rutina', () => asignarRutina(id, nombre)));
  if (puede('mensajes.enviar')) acciones.append(boton('Enviar mensaje', () => formulario(`Mensaje para ${nombre}`,
    [campo('Mensaje', el('textarea', { name: 'texto', required: true, maxlength: 500, rows: 4 }))], 'Enviar', async (datos) => {
      await api(`/admin/socios/${id}/mensajes`, { metodo: 'POST', cuerpo: { texto: datos.get('texto') } });
      avisar('Mensaje enviado.');
      abrirDetalle(id);
    })));
  if (puede('pagos.gestionar')) acciones.append(boton('Registrar pago', () => formulario(`Pago de ${nombre}`, [
    campo('Plan', entrada('plan', { minlength: 2, maxlength: 60, value: 'Mensual' })),
    campo('Monto', entrada('monto', { type: 'number', min: 0, max: 100000, step: '0.01' })),
    campo('Meses', entrada('meses', { type: 'number', min: 1, max: 12, value: 1 })),
  ], 'Registrar', async (datos) => {
    await api(`/admin/socios/${id}/pagos`, { metodo: 'POST', cuerpo: { plan: datos.get('plan'), monto: Number(datos.get('monto')), meses: Number(datos.get('meses')) } });
    avisar('Pago registrado.');
    abrirDetalle(id);
  })));
}

/** Formulario con una lista de ejercicios por cada día disponible del socio. */
async function asignarRutina(id, nombre) {
  let datos;
  try { datos = await api(`/admin/socios/${id}/ejercicios`); } catch (error) { avisar(error.message, true); return; }
  const actual = (await api(`/admin/socios/${id}`)).rutina;
  const bloques = datos.dias.map((dia) => {
    const elegidos = (actual.find((r) => r.dia === dia)?.ejercicios ?? []).map((e) => String(e.ejercicio_id));
    return el('details', {}, el('summary', {}, `${etiqueta(dia)} (${elegidos.length} ejercicios)`),
      casillas(`dia-${dia}`, datos.ejercicios.map((e) => [String(e.id), `${e.nombre} · ${etiqueta(e.grupo_muscular)}`]), elegidos));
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

async function pintarClases() {
  const { clases } = await api('/admin/clases');
  $('#lista-clases').replaceChildren(...(clases.length ? clases.map((c) => el('li', {},
    el('div', {}, el('b', {}, c.nombre), el('small', { class: 'sub' }, `${c.inicio.replace('T', ' ')} · ${c.ocupados}/${c.cupo} lugares`),
      el('span', { class: 'suave' }, c.inscritos.join(', ') || 'Sin inscritos')),
    boton('Borrar', () => confirmar(`¿Borrar la clase «${c.nombre}»?`, async () => {
      await api(`/admin/clases/${c.id}`, { metodo: 'DELETE' });
      await pintarClases();
    }), 'peligro')))
    : [el('li', { class: 'suave' }, 'No hay clases programadas.')]));
}

function nuevaClase() {
  formulario('Nueva clase', [
    campo('Nombre', entrada('nombre', { minlength: 2, maxlength: 60, placeholder: 'Spinning' })),
    campo('Fecha y hora', entrada('inicio', { type: 'datetime-local' })),
    campo('Cupo', entrada('cupo', { type: 'number', min: 1, max: 100, value: 12 })),
  ], 'Crear clase', async (datos) => {
    await api('/admin/clases', { metodo: 'POST', cuerpo: { nombre: datos.get('nombre'), inicio: datos.get('inicio'), cupo: Number(datos.get('cupo')) } });
    avisar('Clase creada.');
    await pintarClases();
  });
}

SECCIONES.splice(2, 0, ['clases', 'Clases', 'clases.gestionar', pintarClases]);
$('#clase-nueva').addEventListener('click', nuevaClase);
