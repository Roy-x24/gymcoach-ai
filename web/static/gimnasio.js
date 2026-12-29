'use strict';
// Pestaña «Gimnasio» (clases, membresía, visitas, afluencia y mensajes) y recuperación de contraseña.

const MEMBRESIA = { sin: 'Sin membresía', al_dia: 'Al día', vencida: 'Vencida' };

function marcarSinLeer(cuantos) {
  const globo = $('#tab-gimnasio .globo');
  globo.hidden = !cuantos;
  globo.textContent = cuantos;
  $('#tab-gimnasio').setAttribute('aria-label', cuantos ? `Gimnasio, ${plural(cuantos, 'mensaje nuevo', 'mensajes nuevos')}` : 'Gimnasio');
}

// --------------------------------------------------------------------- clases
/** Qué puede hacer el socio con una clase: [texto, recurso, método, estilo]. */
function accionClase(c) {
  if (c.reservada) return ['Cancelar reserva', 'reserva', 'DELETE', 'secundario'];
  if (c.turno) return ['Salir de la espera', 'espera', 'DELETE', 'secundario'];
  if (c.ocupados >= c.cupo || c.en_espera) return ['Unirme a la espera', 'espera', 'POST', 'secundario'];
  return ['Reservar', 'reserva', 'POST', 'primario'];
}

function lugares(c) {
  if (c.reservada) return 'Tienes tu lugar';
  if (c.turno) return `Llena. Eres el número ${c.turno} en la espera`;
  if (c.ocupados >= c.cupo || c.en_espera) return `Llena, ${plural(c.en_espera, 'persona', 'personas')} en espera`;
  const libres = c.cupo - c.ocupados;
  return `${libres === 1 ? 'Queda' : 'Quedan'} ${plural(libres, 'lugar', 'lugares')} de ${c.cupo}`;
}

function filaClase(c) {
  const [texto, recurso, metodo, estilo] = accionClase(c);
  const boton = el('button', { type: 'button', class: `boton ${estilo} compacto`, 'aria-label': `${texto}: ${c.nombre}, ${fechaHora(c.inicio)}` }, texto);
  boton.addEventListener('click', async () => {
    if (await conBoton(boton, () => api(`/gimnasio/clases/${c.id}/${recurso}`, { metodo }))) {
      avisar({ 'Cancelar reserva': 'Reserva cancelada.', 'Salir de la espera': 'Saliste de la espera.', 'Unirme a la espera': 'Estás en la espera. Te avisaremos si se libera un lugar.' }[texto] ?? 'Clase reservada.');
    }
    cargarGimnasio();
  });
  return el('li', { class: c.reservada ? 'reservada' : null },
    bloqueFecha(c.inicio),
    el('div', { class: 'agenda-texto' }, el('b', {}, c.nombre), el('span', {}, `${horaDe(c.inicio)}. ${lugares(c)}`)), boton);
}

// ------------------------------------------------------------ membresía y visitas
function datosCuenta(d) {
  const m = d.membresia;
  const dato = (rotulo, valor, detalle, tono = '') => el('div', { class: tono || null }, el('dt', {}, rotulo), el('dd', {}, el('b', {}, valor), el('span', {}, detalle)));
  const ultima = d.entradas[0];
  return [
    dato('Membresía', MEMBRESIA[m.estado], m.hasta ? `Plan ${m.plan}, ${textoVence(m.dias)} (${fechaCorta(m.hasta)})` : 'Pregunta en la recepción por los planes.', m.dias !== null && m.dias <= 7 ? 'alerta' : ''),
    dato('Visitas este mes', d.visitas.este_mes, `${d.visitas.mes_anterior} el mes pasado.${ultima ? ` La última, el ${fechaCorta(ultima.fecha)} a las ${ultima.hora}.` : ''}`),
  ];
}

async function cargarGimnasio() {
  let datos;
  try { datos = await api('/gimnasio'); } catch (error) { manejarError(error); return; }
  $('#gim-cuenta').replaceChildren(...datosCuenta(datos));
  $('#gim-afluencia').replaceChildren(...bloqueAfluencia(datos.afluencia));
  $('#gim-clases').replaceChildren(...(datos.clases.length ? datos.clases.map(filaClase)
    : [el('li', { class: 'suave' }, 'No hay clases programadas por ahora.')]));
  $('#gim-mensajes').replaceChildren(hilo(datos.mensajes, (m) => m.del_socio, 'Aún no hay mensajes. Escribe el primero y tu entrenador lo verá en su panel.'));
  if (datos.sin_leer) {
    try { await api('/gimnasio/mensajes/leidos', { metodo: 'POST' }); } catch { return; }
  }
  marcarSinLeer(0);
}

async function enviarAlGimnasio() {
  const caja = $('#gim-texto');
  const texto = caja.value.trim();
  if (!texto) { caja.focus(); return; }
  if (!await conBoton($('#form-gimnasio button'), () => api('/gimnasio/mensajes', { metodo: 'POST', cuerpo: { texto } }))) return;
  caja.value = '';
  avisar('Mensaje enviado.');
  cargarGimnasio();
}

$('#form-gimnasio').addEventListener('submit', (e) => { e.preventDefault(); enviarAlGimnasio(); });

// -------------------------------------------------------------- recuperar clave
(() => {
  const abrir = $('#olvide-clave');
  const dialogo = $('#dialogo-recuperar');
  const form = $('#form-recuperar');
  let pedido = false;

  abrir.addEventListener('click', () => {
    pedido = false;
    form.reset();
    $('#rec-correo').value = $('#entrar-correo').value;
    $('#rec-paso2').hidden = true;
    $('#rec-enviar').textContent = 'Enviar código';
    dialogo.showModal();
  });
  $('#rec-cerrar').addEventListener('click', () => dialogo.close());

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const correo = $('#rec-correo').value.trim();
    try {
      if (!pedido) {
        const r = await api('/recuperar', { metodo: 'POST', cuerpo: { correo } });
        pedido = true;
        $('#rec-paso2').hidden = false;
        $('#rec-enviar').textContent = 'Cambiar contraseña';
        avisar(r.mensaje);
      } else {
        await api('/restablecer', { metodo: 'POST', cuerpo: { correo, codigo: $('#rec-codigo').value, clave: $('#rec-clave').value } });
        dialogo.close();
        avisar('Contraseña cambiada. Ya puedes entrar.');
      }
    } catch (error) { avisar(error.message, true); }
  });
})();
