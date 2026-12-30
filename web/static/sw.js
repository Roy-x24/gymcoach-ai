'use strict';
/* GymCoach AI – service worker.
 * - Páginas y estáticos: red primero (siempre lo último), caché si no hay conexión.
 * - Datos personales (GET /api/...): red primero y copia en `gc-datos` para verlos sin conexión.
 *   Esa copia se borra al cerrar sesión (ver limpiarDatosLocales en pwa.js).
 * - Escrituras (POST/PUT), chat y recordatorios: nunca se interceptan ni se guardan. */

const VERSION = 'v9';
const CACHE_ESTATICOS = `gc-estaticos-${VERSION}`;
const CACHE_DATOS = 'gc-datos';
const PRECARGA = [
  '/', '/app', '/manifest.webmanifest',
  '/static/styles.css', '/static/iconos.svg', '/static/plan.js', '/static/demo.js', '/static/landing.css', '/static/favicon.svg',
  '/static/base.js', '/static/app.js', '/static/hoy.js', '/static/animaciones.js', '/static/entreno.js', '/static/logros.js',
  '/static/fuerza.js', '/static/nutricion.js', '/static/telegram.js', '/static/pwa.js', '/static/landing.js',
  '/static/inteligente.js', '/static/gimnasio.js', '/static/voz.js', '/static/reporte.js', '/static/medidas.js', '/static/diario.js', '/static/calentamiento.json', '/static/alimentos.json',
  '/static/fichas.json', '/static/icono-192.png', '/static/icono-512.png',
];
// Solo lecturas sin parámetros sensibles; el resto de /api/ va siempre a la red.
const API_OFFLINE = ['/api/yo', '/api/rutina', '/api/progreso', '/api/cargas', '/api/nutricion', '/api/opciones', '/api/descarga', '/api/medidas', '/api/diario', '/api/metas', '/api/rutina/historial'];
// Nunca se guardan: fotos, administración, Telegram ni nada que no esté en la lista de arriba.

self.addEventListener('install', (evento) => {
  evento.waitUntil(
    caches.open(CACHE_ESTATICOS)
      .then((cache) => Promise.allSettled(PRECARGA.map((url) => cache.add(url))))
      .then(() => self.skipWaiting()));
});

self.addEventListener('activate', (evento) => {
  evento.waitUntil(
    caches.keys()
      .then((claves) => Promise.all(claves
        .filter((c) => c.startsWith('gc-estaticos-') && c !== CACHE_ESTATICOS)
        .map((c) => caches.delete(c))))
      .then(() => self.clients.claim()));
});

async function redPrimero(peticion, nombreCache) {
  const cache = await caches.open(nombreCache);
  try {
    const respuesta = await fetch(peticion);
    // La demostración nunca se guarda: se mezclaría con los datos reales de la cuenta.
    if (respuesta.ok && !respuesta.headers.has('X-GymCoach-Demo')) cache.put(peticion, respuesta.clone());
    return respuesta;
  } catch {
    const guardada = await cache.match(peticion);
    if (guardada) return guardada;
    throw new Error('sin conexión');
  }
}

self.addEventListener('fetch', (evento) => {
  const peticion = evento.request;
  const url = new URL(peticion.url);
  if (peticion.method !== 'GET' || url.origin !== self.location.origin) return;

  if (url.pathname.startsWith('/api/')) {
    if (!API_OFFLINE.includes(url.pathname)) return;
    evento.respondWith(redPrimero(peticion, CACHE_DATOS).catch(() => new Response(
      JSON.stringify({ detail: 'Sin conexión.' }), { status: 503, headers: { 'Content-Type': 'application/json' } })));
    return;
  }
  if (url.pathname.startsWith('/recordatorios/')) return;
  evento.respondWith(redPrimero(peticion, CACHE_ESTATICOS).catch(() => caches.match('/app')));
});
