'use strict';
// Pestaña «Gimnasio» (mensajes, membresía y clases) y recuperación de contraseña.

const MEMBRESIA = { sin: 'Sin membresía registrada', al_dia: 'Al día', vencida: 'Vencida' };
const cuando = (iso) => new Date(iso).toLocaleString('es', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

function marcarSinLeer(cuantos) {
  const rotulo = $('#tab-gimnasio span');
  rotulo.textContent = cuantos ? `Gimnasio (${cuantos})` : 'Gimnasio';
}

async function avisoGimnasio() {
  try { marcarSinLeer((await api('/gimnasio')).sin_leer); } catch { /* sin conexión: sin aviso */ }
}

async function cargarGimnasio() {
  let datos;
  try { datos = await api('/gimnasio'); } catch (error) { avisar(error.message, true); return; }
  const m = datos.membresia;
  $('#gim-membresia').replaceChildren(el('p', {}, el('b', {}, MEMBRESIA[m.estado]),
    m.hasta ? ` · plan ${m.plan} · hasta ${m.hasta}` : ''));
  $('#gim-mensajes').replaceChildren(...(datos.mensajes.length
    ? datos.mensajes.map((x) => el('li', {}, el('b', {}, x.autor), el('small', {}, ` · ${cuando(x.fecha)}${x.leido ? '' : ' · nuevo'}`), el('p', {}, x.texto)))
    : [el('li', { class: 'suave' }, 'No tienes mensajes.')]));
  $('#gim-clases').replaceChildren(...(datos.clases.length
    ? datos.clases.map((c) => {
      const llena = c.ocupados >= c.cupo;
      const boton = el('button', { type: 'button', class: `boton compacto ${c.reservada ? 'secundario' : 'primario'}` },
        c.reservada ? 'Cancelar reserva' : (llena ? 'Llena' : 'Reservar'));
      boton.disabled = llena && !c.reservada;
      boton.addEventListener('click', async () => {
        boton.disabled = true;
        try { await api(`/gimnasio/clases/${c.id}/reserva`, { metodo: c.reservada ? 'DELETE' : 'POST' }); }
        catch (error) { avisar(error.message, true); }
        cargarGimnasio();
      });
      return el('li', {}, el('div', {}, el('b', {}, c.nombre), el('small', {}, ` · ${cuando(c.inicio)} · ${c.ocupados}/${c.cupo} lugares`)), boton);
    })
    : [el('li', { class: 'suave' }, 'No hay clases programadas.')]));
  if (datos.sin_leer) {
    try { await api('/gimnasio/mensajes/leidos', { metodo: 'POST' }); } catch { return; }
  }
  marcarSinLeer(0);
}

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
