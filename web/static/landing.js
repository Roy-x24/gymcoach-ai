'use strict';
/* GymCoach AI – landing. Si ya hay sesión, los botones llevan directo al panel.
 * Nunca se inserta HTML: solo textContent y atributos (CSP y pruebas de seguridad). */

async function haySesion() {
  try {
    const respuesta = await fetch('/api/yo', {
      credentials: 'same-origin', headers: { 'X-Requested-With': 'gymcoach' },
    });
    return respuesta.ok;
  } catch {
    return false; // la landing funciona igual sin la API
  }
}

document.addEventListener('DOMContentLoaded', async () => {
  if (!(await haySesion())) return;
  for (const enlace of document.querySelectorAll('[data-cta]')) {
    enlace.href = '/app';
    enlace.textContent = 'Ir a mi panel';
    enlace.hidden = Boolean(enlace.closest('.l-acciones')) && enlace.dataset.cta === 'entrar'; // basta un botón
  }
});
