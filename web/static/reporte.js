'use strict';
// Reporte de los últimos 7 días, listo para imprimir o guardar como PDF.
(() => {
  const boton = $('#ver-reporte');
  if (!boton) return;

  function cerrar() {
    $('#reporte')?.remove();
    document.body.classList.remove('con-reporte');
    boton.focus();
  }

  function fila(nombre, valor) {
    return el('tr', {}, el('th', { scope: 'row' }, nombre), el('td', {}, valor));
  }

  function hoja(r) {
    const peso = r.variacion_peso_kg === null ? 'Sin datos suficientes'
      : `${r.variacion_peso_kg > 0 ? '+' : ''}${r.variacion_peso_kg} kg`;
    const cerrarBoton = el('button', { type: 'button', class: 'boton secundario' }, 'Cerrar');
    const imprimir = el('button', { type: 'button', class: 'boton primario' }, 'Imprimir o guardar PDF');
    cerrarBoton.addEventListener('click', cerrar);
    imprimir.addEventListener('click', () => window.print());
    return el('div', { id: 'reporte', class: 'reporte', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'titulo-reporte' },
      el('article', { class: 'reporte-hoja' },
        el('h2', { id: 'titulo-reporte' }, `Reporte semanal de ${r.nombre}`),
        el('p', {}, `Del ${r.desde} al ${r.hasta} · GymCoach AI`),
        el('table', {}, el('tbody', {},
          fila('Entrenos', `${r.entrenos} de ${r.planificados} planificados`),
          fila('Racha actual', `${r.racha} ${r.racha === 1 ? 'día' : 'días'}`),
          fila('Cambio de peso', peso),
          fila('Récords', r.records.length ? r.records.join('; ') : 'Ninguno esta semana'))),
        el('h3', {}, 'Días registrados'),
        r.dias.length
          ? el('table', {},
            el('thead', {}, el('tr', {}, el('th', {}, 'Fecha'), el('th', {}, 'Peso'), el('th', {}, 'Entreno'))),
            el('tbody', {}, r.dias.map((d) => el('tr', {},
              el('td', {}, d.fecha), el('td', {}, `${d.peso_kg} kg`), el('td', {}, d.completado ? 'Completado' : 'No')))))
          : el('p', {}, 'No hay registros en estos días.'),
        el('div', { class: 'reporte-acciones' }, cerrarBoton, imprimir)));
  }

  boton.addEventListener('click', async () => {
    try {
      const datos = await api('/reporte');
      cerrar();
      document.body.classList.add('con-reporte');
      document.body.append(hoja(datos));
      $('#reporte .boton.primario').focus();
    } catch (error) {
      avisar(error.message, true);
    }
  });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && $('#reporte')) cerrar(); });
})();
