'use strict';
// Metas del socio (en «Mi progreso») y rutinas anteriores (en «Mi rutina»).

const UNIDAD_META = { peso: 'kg', carga: 'kg', constancia: 'entrenos' };
const fechaCorta = (iso) => new Date(`${iso.slice(0, 10)}T12:00`).toLocaleDateString('es', { day: 'numeric', month: 'short', year: 'numeric' });

// ---------------------------------------------------------------------- metas
function tituloMeta(m) {
  if (m.tipo === 'peso') return `${m.objetivo < m.inicial ? 'Bajar' : 'Subir'} a ${kilos(m.objetivo)} kg`;
  if (m.tipo === 'carga') return `${m.ejercicio}: ${kilos(m.objetivo)} kg`;
  return `Completar ${m.objetivo} entrenos`;
}

function filaMeta(m) {
  const quedan = { activa: `quedan ${plural(m.dias_restantes, 'día', 'días')}`, cumplida: 'cumplida', vencida: 'venció sin cumplirse' }[m.estado];
  const borrar = el('button', { type: 'button', class: 'boton secundario compacto', 'aria-label': `Borrar meta: ${tituloMeta(m)}` }, 'Borrar');
  borrar.addEventListener('click', async () => {
    const r = await conBoton(borrar, () => api(`/metas/${m.id}`, { metodo: 'DELETE' }));
    if (r) pintarListaMetas(r.metas);
  });
  return el('li', { class: `meta meta-estado-${m.estado}` },
    el('div', {}, el('b', {}, tituloMeta(m)), el('br'),
      el('small', {}, `Vas en ${kilos(m.actual)} ${UNIDAD_META[m.tipo]} · hasta el ${fechaCorta(m.limite)} · `, el('b', {}, quedan))),
    borrar,
    el('progress', { max: 100, value: m.porcentaje, 'aria-label': `Avance: ${m.porcentaje} %` }));
}

function pintarListaMetas(metas) {
  $('#lista-metas').replaceChildren(...(metas.length ? metas.map(filaMeta)
    : [el('li', { class: 'suave' }, 'Aún no tienes metas. Crea una y su avance se calculará con tus registros.')]));
}

function ajustarFormularioMeta() {
  const tipo = $('#meta-tipo').value;
  $('#meta-ejercicio-campo').hidden = tipo !== 'carga';
  $('#meta-objetivo-rotulo').textContent = { peso: 'Peso objetivo (kg)', carga: 'Carga objetivo (kg)', constancia: 'Número de entrenos' }[tipo];
  $('#meta-objetivo').step = tipo === 'constancia' ? '1' : '0.5';
}

async function pintarMetas() {
  try {
    const [{ metas }, { dias }] = await Promise.all([api('/metas'), api('/rutina')]);
    pintarListaMetas(metas);
    const ejercicios = new Map(dias.flatMap((d) => d.ejercicios).filter((e) => e.medida !== 'segundos').map((e) => [e.ejercicio_id, e.nombre]));
    $('#meta-ejercicio').replaceChildren(...[...ejercicios].map(([id, nombre]) => el('option', { value: id }, nombre)));
    $('#meta-tipo [value="carga"]').disabled = !ejercicios.size;
  } catch (error) { manejarError(error); }
}

async function guardarMeta() {
  const tipo = $('#meta-tipo').value;
  const cuerpo = { tipo, objetivo: Number($('#meta-objetivo').value), limite: $('#meta-limite').value };
  if (tipo === 'carga') cuerpo.ejercicio_id = Number($('#meta-ejercicio').value);
  const r = await conBoton($('#form-meta button'), () => api('/metas', { metodo: 'POST', cuerpo }));
  if (!r) return;
  pintarListaMetas(r.metas);
  $('#form-meta').reset();
  ajustarFormularioMeta();
  $('#nueva-meta').open = false;
  avisar('Meta guardada.');
}

// ---------------------------------------------------------- rutinas anteriores
function filaHistorial(r) {
  const restaurar = el('button', { type: 'button', class: 'boton secundario compacto', 'aria-label': `Restaurar la rutina del ${fechaCorta(r.archivada)}` }, 'Restaurar');
  restaurar.addEventListener('click', async () => {
    const hecha = await conBoton(restaurar, () => api(`/rutina/historial/${r.id}/restaurar`, { metodo: 'POST' }));
    if (hecha) { avisar('Rutina restaurada. La que tenías quedó en el historial.'); cargarRutina(); mostrarHoy(); }
  });
  return el('li', {},
    el('div', {}, el('b', {}, `Usada hasta el ${fechaCorta(r.archivada)}`),
      r.dias.map((d) => el('p', { class: 'suave' }, `${etiqueta(d.dia)}: ${d.ejercicios.map((e) => e.nombre).join(', ')}`))),
    restaurar);
}

async function pintarHistorial() {
  const caja = $('#historial-rutinas');
  try {
    const { rutinas } = await api('/rutina/historial');
    caja.hidden = !rutinas.length;
    $('summary', caja).textContent = `Rutinas anteriores (${rutinas.length})`;
    $('#lista-historial').replaceChildren(...rutinas.map(filaHistorial));
  } catch { caja.hidden = true; } // es un extra: la rutina actual se ve igual
}

document.addEventListener('DOMContentLoaded', () => {
  const manana = new Date(Date.now() + 86400000);
  $('#meta-limite').min = manana.toISOString().slice(0, 10);
  $('#meta-tipo').addEventListener('change', ajustarFormularioMeta);
  $('#form-meta').addEventListener('submit', (e) => { e.preventDefault(); if (e.target.reportValidity()) guardarMeta(); });
  ajustarFormularioMeta();
});
