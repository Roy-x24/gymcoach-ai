'use strict';
/* GymCoach AI – app instalable (PWA): service worker, botón «Instalar» y aviso sin conexión.
 * Se carga también en la landing, así que todos los elementos son opcionales. */

const CACHE_DATOS = 'gc-datos';
let instalacion = null;

/** Borra los datos personales guardados para el modo sin conexión (al salir de la cuenta). */
function limpiarDatosLocales() {
  try { window.caches?.delete(CACHE_DATOS); } catch { /* sin Cache API */ }
}

function actualizarConexion() {
  const aviso = document.getElementById('sin-conexion');
  if (aviso) aviso.hidden = navigator.onLine;
  const enviar = document.getElementById('enviar-chat');
  if (enviar) enviar.disabled = !navigator.onLine || (typeof estado !== 'undefined' && estado.enviando);
}

function prepararInstalacion() {
  const botones = [...document.querySelectorAll('[data-instalar], #boton-instalar')];
  window.addEventListener('beforeinstallprompt', (evento) => {
    evento.preventDefault();
    instalacion = evento;
    for (const boton of botones) boton.hidden = false;
  });
  window.addEventListener('appinstalled', () => {
    instalacion = null;
    for (const boton of botones) boton.hidden = true;
  });
  for (const boton of botones) {
    boton.addEventListener('click', async () => {
      if (!instalacion) return;
      instalacion.prompt();
      await instalacion.userChoice;
      instalacion = null;
      for (const b of botones) b.hidden = true;
    });
  }
}

function registrarServiceWorker() {
  if (!('serviceWorker' in navigator)) return;
  navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => { /* sin HTTPS no hay modo sin conexión */ });
}

window.addEventListener('online', actualizarConexion);
window.addEventListener('offline', actualizarConexion);
document.addEventListener('DOMContentLoaded', () => {
  actualizarConexion();
  prepararInstalacion();
  registrarServiceWorker();
});
