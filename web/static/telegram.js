'use strict';
/* GymCoach AI – vinculación de Telegram desde el perfil con un código de un solo uso.
 * El chat id nunca se escribe a mano: lo guarda el bot al recibir el código. */

const ESPERA_VINCULO_MS = 3000;
const MAX_ESPERA_VINCULO = 10 * 60 * 1000;
let vigilanciaVinculo = null;

function dejarDeVigilarVinculo() {
  clearInterval(vigilanciaVinculo);
  vigilanciaVinculo = null;
}

/** Espera a que el bot reciba el código y entonces actualiza el perfil. */
function vigilarVinculo() {
  dejarDeVigilarVinculo();
  const limite = Date.now() + MAX_ESPERA_VINCULO;
  vigilanciaVinculo = setInterval(async () => {
    if (!$('#dialogo-perfil').open || Date.now() > limite) { dejarDeVigilarVinculo(); return; }
    try {
      if ((await api('/telegram')).vinculado) {
        dejarDeVigilarVinculo();
        avisar('¡Telegram vinculado! Te escribí un mensaje de bienvenida.');
        pintarTelegram();
      }
    } catch { /* se reintenta en el siguiente ciclo */ }
  }, ESPERA_VINCULO_MS);
}

function botonTelegram(texto, tipo, accion) {
  const boton = el('button', { type: 'button', class: `boton ${tipo} compacto` }, texto);
  boton.addEventListener('click', () => accion(boton));
  return boton;
}

async function pedirCodigo(boton) {
  const datos = await conBoton(boton, () => api('/telegram/codigo', { metodo: 'POST' }));
  if (!datos) return;
  $('#perfil-telegram').replaceChildren(
    el('p', {}, 'Toca el botón para abrir Telegram y pulsa ', el('b', {}, 'Iniciar'), ':'),
    datos.enlace
      ? el('a', { class: 'boton primario compacto', href: datos.enlace, target: '_blank', rel: 'noopener noreferrer' }, 'Abrir Telegram')
      : null,
    el('p', { class: 'suave' }, `O envía al bot${datos.bot ? ` @${datos.bot}` : ''} este mensaje (vale ${datos.minutos} minutos):`),
    el('code', { class: 'codigo-vinculo' }, `/vincular ${datos.codigo}`),
    el('p', { class: 'suave' }, 'Esperando a que lo envíes…'));
  vigilarVinculo();
}

async function desvincular(boton) {
  if (!await conBoton(boton, () => api('/telegram/desvincular', { metodo: 'POST' }))) return;
  avisar('Telegram desvinculado.');
  pintarTelegram();
}

async function pintarTelegram() {
  const caja = $('#perfil-telegram');
  dejarDeVigilarVinculo();
  caja.replaceChildren(el('p', { class: 'suave' }, 'Consultando…'));
  let datos;
  try { datos = await api('/telegram'); }
  catch { caja.replaceChildren(el('p', { class: 'suave' }, 'No pude consultar el estado de Telegram.')); return; }

  if (datos.vinculado) {
    caja.replaceChildren(
      el('p', {}, '✅ Vinculado. Recibes tus recordatorios y puedes escribirle al bot: ',
        el('code', {}, '/hoy'), ' ', el('code', {}, '/peso 72.5'), ' ', el('code', {}, '/racha'), ' ', el('code', {}, '/records')),
      botonTelegram('Desvincular', 'secundario', desvincular));
  } else if (datos.bot_activo) {
    caja.replaceChildren(
      el('p', { class: 'suave' }, 'Recibe recordatorios, anota tu peso y habla con tu coach desde Telegram.'),
      botonTelegram('Vincular Telegram', 'primario', pedirCodigo));
  } else {
    caja.replaceChildren(el('p', { class: 'suave' },
      'El bot de Telegram no está activo en este servidor (configura TELEGRAM_BOT_ACTIVO y TELEGRAM_BOT_TOKEN).'));
  }
}

document.addEventListener('DOMContentLoaded', () => {
  $('#dialogo-perfil').addEventListener('close', dejarDeVigilarVinculo);
});
