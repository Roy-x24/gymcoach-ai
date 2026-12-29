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
      const llena = c.ocupados >= c.cupo || c.en_espera > 0;
      const [texto, recurso, metodo] = c.reservada ? ['Cancelar reserva', 'reserva', 'DELETE']
        : c.turno ? ['Salir de la espera', 'espera', 'DELETE'] : llena ? ['Unirme a la espera', 'espera', 'POST'] : ['Reservar', 'reserva', 'POST'];
      const boton = el('button', { type: 'button', class: `boton compacto ${metodo === 'POST' && !llena ? 'primario' : 'secundario'}`, 'aria-label': `${texto}: ${c.nombre}` }, texto);
      boton.addEventListener('click', async () => {
        boton.disabled = true;
        try { await api(`/gimnasio/clases/${c.id}/${recurso}`, { metodo }); }
        catch (error) { avisar(error.message, true); }
        cargarGimnasio();
      });
      return el('li', {}, el('div', {}, el('b', {}, c.nombre), el('small', {}, ` · ${cuando(c.inicio)} · ${c.ocupados}/${c.cupo} lugares${c.turno ? ` · eres el número ${c.turno} en espera` : c.en_espera ? ` · ${c.en_espera} en espera` : ''}`)), boton);
    })
    : [el('li', { class: 'suave' }, 'No hay clases programadas.')]));
  $('#gim-entradas').textContent = datos.entradas.length ? `Última entrada: ${datos.entradas[0].fecha} a las ${datos.entradas[0].hora}.` : '';
  if (datos.sin_leer) {
    try { await api('/gimnasio/mensajes/leidos', { metodo: 'POST' }); } catch { return; }
  }
  marcarSinLeer(0);
}

// ------------------------------------------------------------ pase de entrada
(() => {
  const dialogo = $('#dialogo-pase');
  let reloj = null;

  function dibujarQR(filas) {
    const margen = 4; // zona blanca que exige la norma del QR
    const lado = filas.length + margen * 2;
    const trazo = filas.flatMap((fila, y) => [...fila].map((c, x) => (c === '1' ? `M${x + margen} ${y + margen}h1v1h-1z` : ''))).join('');
    const dibujo = svg('svg', { viewBox: `0 0 ${lado} ${lado}`, role: 'img', 'aria-label': 'Código QR del pase', 'shape-rendering': 'crispEdges' });
    dibujo.append(svg('path', { d: trazo }));
    $('#pase-qr').replaceChildren(dibujo);
  }

  async function pedir(boton) {
    const pase = await conBoton(boton, () => api('/gimnasio/pase', { metodo: 'POST' }));
    if (!pase) return;
    dibujarQR(pase.qr);
    $('#pase-codigo').textContent = `${pase.codigo.slice(0, 4)}-${pase.codigo.slice(4)}`;
    const vence = Date.now() + pase.segundos * 1000;
    const contar = () => {
      const faltan = Math.max(0, Math.ceil((vence - Date.now()) / 1000));
      $('#pase-tiempo').textContent = faltan ? `Vence en ${faltan} s` : 'Este pase ya venció. Genera otro.';
      if (!faltan) { clearInterval(reloj); $('#pase-qr').replaceChildren(); $('#pase-codigo').textContent = ''; }
    };
    clearInterval(reloj);
    reloj = setInterval(contar, 1000);
    contar();
    if (!dialogo.open) abrirDialogo(dialogo);
  }

  for (const id of ['#abrir-pase', '#pase-nuevo']) $(id).addEventListener('click', (e) => pedir(e.currentTarget));
  dialogo.addEventListener('close', () => { clearInterval(reloj); cargarGimnasio(); });
})();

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
