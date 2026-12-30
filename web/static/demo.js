'use strict';
// Modo demostración del dueño: barra para cambiar de rol, reiniciar y salir. Se usa en la app y en el panel.
/** Marca las peticiones de una página de demostración: si vence, el servidor nunca responde con datos reales. */
function cabeceraDemo() {
  return document.body.classList.contains('con-demo') ? { 'X-GymCoach-Demo': '1' } : {};
}

/** Si la demostración venció, vuelve al panel real. */
function revisarDemo(estadoHttp) {
  if (estadoHttp === 401 && document.body.classList.contains('con-demo')) location.assign('/admin');
}

(() => {
  const ROLES = [['admin', 'Dueño'], ['entrenador', 'Entrenador'], ['socio', 'Socio']];
  const destino = (rol) => (rol === 'socio' ? '/app' : '/admin');

  async function ir(ruta, cuerpo, pagina) {
    const botones = $$('.demo-barra button');
    botones.forEach((b) => { b.disabled = true; });
    try {
      const r = await api(`/demo/${ruta}`, { metodo: 'POST', cuerpo });
      await window.caches?.delete('gc-datos'); // lo guardado sin conexión es de la otra cuenta
      location.assign(pagina ?? destino(r.rol));
    } catch (error) {
      avisar(error.message, true);
      botones.forEach((b) => { b.disabled = false; });
    }
  }

  function pulsador(texto, accion, activo) {
    const b = el('button', { type: 'button', 'aria-pressed': activo === undefined ? null : String(activo) }, texto);
    b.addEventListener('click', accion);
    return b;
  }

  function barra(actual) {
    document.body.classList.add('con-demo');
    document.body.prepend(el('div', { class: 'demo-barra', role: 'region', 'aria-label': 'Demostración' },
      el('p', {}, el('b', {}, 'Demostración.'), ' Datos inventados: nada de lo que hagas aquí toca tu gimnasio.'),
      el('div', { role: 'group', 'aria-label': 'Ver como' },
        ROLES.map(([rol, texto]) => pulsador(texto, () => ir('entrar', { rol }), rol === actual))),
      el('div', {}, pulsador('Reiniciar datos', (e) => { e.currentTarget.textContent = 'Reiniciando…'; ir('reiniciar'); }), pulsador('Salir de la demostración', () => ir('salir', undefined, '/admin')))));
    for (const id of ['#boton-salir', '#admin-salir']) { const b = $(id); if (b) b.hidden = true; }
  }

  document.addEventListener('DOMContentLoaded', async () => {
    const abrir = $('#abrir-demo');
    abrir?.addEventListener('click', async () => {
      abrir.disabled = true;
      abrir.textContent = 'Preparando los datos…'; // la primera vez se crean desde cero
      await ir('entrar', { rol: 'admin' });
      abrir.textContent = 'Ver demostración';
      abrir.disabled = false;
    });
    try {
      const { activa, rol } = await api('/demo/estado');
      if (activa) { barra(rol); abrir?.remove(); }
    } catch { /* sin conexión: sin demostración */ }
  });
})();
