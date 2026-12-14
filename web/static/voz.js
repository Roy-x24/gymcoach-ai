'use strict';
// Dictado por voz para el chat. Usa el reconocimiento del navegador; el texto no se envía solo.
(() => {
  const Reconocimiento = window.SpeechRecognition || window.webkitSpeechRecognition;
  const boton = $('#dictar');
  if (!Reconocimiento || !boton) return;
  boton.hidden = false;
  let activo = null;

  boton.addEventListener('click', () => {
    if (activo) { activo.stop(); return; }
    const caja = $('#entrada-chat');
    const previo = caja.value ? `${caja.value.trim()} ` : '';
    const voz = new Reconocimiento();
    voz.lang = 'es-PA';
    voz.interimResults = true;
    voz.addEventListener('result', (evento) => {
      const dicho = Array.from(evento.results, (r) => r[0].transcript).join('');
      caja.value = `${previo}${dicho}`.slice(0, caja.maxLength);
      ajustarAltura();
    });
    voz.addEventListener('error', (evento) => {
      if (evento.error === 'aborted') return;
      avisar(evento.error === 'not-allowed'
        ? 'Permite el micrófono para dictar.'
        : 'No se pudo usar el dictado. Escribe el mensaje.', true);
    });
    voz.addEventListener('end', () => {
      activo = null;
      boton.setAttribute('aria-pressed', 'false');
      caja.focus();
    });
    activo = voz;
    boton.setAttribute('aria-pressed', 'true');
    voz.start();
  });
})();
