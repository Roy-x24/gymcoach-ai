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

/** La semana de ejemplo se puede tocar: cada ejercicio muestra su animación en la cabecera. */
function mostrarEjercicio(boton) {
  const figura = crearDemo(boton.dataset.demo, '');
  if (!figura) return;
  for (const b of $$('[data-demo]')) b.setAttribute('aria-pressed', String(b === boton));
  $('#l-demo-nombre').textContent = boton.textContent;
  $('#l-demo-figura').replaceChildren(figura);
}

document.addEventListener('DOMContentLoaded', async () => {
  for (const boton of $$('[data-demo]')) {
    boton.addEventListener('click', () => {
      mostrarEjercicio(boton);
      $('.l-demo').scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    });
  }
  $('.l-demo').hidden = false;
  mostrarEjercicio($('[data-demo]'));
  if (!(await haySesion())) return;
  for (const enlace of document.querySelectorAll('[data-cta]')) {
    enlace.href = '/app';
    enlace.textContent = 'Ir a mi panel';
    enlace.hidden = Boolean(enlace.closest('.l-acciones')) && enlace.dataset.cta === 'entrar'; // basta un botón
  }
});
