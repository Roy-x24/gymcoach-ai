'use strict';
/* GymCoach AI – pantalla «Hoy»: la semana, el entreno del día y lo pendiente con el gimnasio.
 * Usa las utilidades de base.js, app.js y logros.js. */

const REGISTROS_SEMANA = 30;
const NOMBRE_CORTO = { lunes: 'Lun', martes: 'Mar', miercoles: 'Mié', jueves: 'Jue', viernes: 'Vie', sabado: 'Sáb', domingo: 'Dom' };
const enumerar = (textos) => new Intl.ListFormat('es').format(textos);
const gruposDe = (sesion) => enumerar([...new Set(sesion.ejercicios.map((e) => etiqueta(e.grupo_muscular).toLowerCase()))]);

function botonAccion(texto, tipo, accion) {
  const boton = el('button', { type: 'button', class: `boton ${tipo}` }, texto);
  boton.addEventListener('click', () => accion(boton));
  return boton;
}

// ------------------------------------------------------------------ la semana
/** Clase y texto de un día. El color nunca va solo: siempre lo acompaña el texto. */
function estadoSemana(fecha, sesion, stats) {
  if (stats.completados.has(aISO(fecha))) return ['hecho', 'Entrenado'];
  if (!sesion) return ['descanso', 'Descanso'];
  if (fecha >= stats.hoy) return ['toca', plural(sesion.ejercicios.length, 'ejercicio', 'ejercicios')];
  return fecha < stats.desde ? ['descanso', 'Sin datos'] : ['falta', 'Sin entrenar'];
}

/** Los siete días con su estado. `alElegir(dia)` se llama al tocar un día con entreno. */
function tiraSemana(dias, stats, alElegir) {
  const lunes = lunesDe(stats.hoy);
  return DIAS_SEMANA.map((dia, i) => {
    const fecha = sumarDias(lunes, i);
    const sesion = dias.find((d) => d.dia === dia);
    const [clase, texto] = estadoSemana(fecha, sesion, stats);
    const esHoy = aISO(fecha) === aISO(stats.hoy);
    const contenido = [el('span', { class: 'tira-dia' }, esHoy ? 'Hoy' : NOMBRE_CORTO[dia]), el('b', {}, fecha.getDate()),
      el('span', { class: 'tira-estado' }, clase === 'hecho' ? icono('hecho') : null, el('span', {}, texto))];
    const caja = sesion
      ? el('button', { type: 'button', 'aria-label': `${etiqueta(dia)} ${fecha.getDate()}: ${texto}. Ver este día` }, contenido)
      : el('div', {}, contenido);
    if (sesion) caja.addEventListener('click', () => alElegir(dia));
    return el('li', { class: `tira-${clase}`, 'aria-current': esHoy ? 'date' : null }, caja);
  });
}

// ----------------------------------------------------------- entreno del día
function listaHoy(sesion) {
  return el('ol', { class: 'ejercicios' }, sesion.ejercicios.map((e) => el('li', {},
    botonEjercicio(e), el('span', { class: 'ejercicio-volumen' }, volumen(e)))));
}

function entrenoDeHoy(dias, hecho) {
  const hoy = diaDeHoy();
  const sesion = dias.find((d) => d.dia === hoy);
  const bloque = (titulo, detalle, acciones, lista = null) => [el('h3', {}, titulo), el('p', { class: 'suave' }, detalle),
    el('div', { class: 'hoy-acciones' }, acciones), lista];
  if (!dias.length) {
    return bloque('Crea tu primera rutina', 'La armamos según tu nivel, tu objetivo, tus días y tu equipo.',
      [botonAccion('Generar mi rutina', 'primario', async (boton) => {
        const nueva = await conBoton(boton, () => api('/rutina/generar', { metodo: 'POST' }));
        if (nueva) { avisar('Rutina generada y guardada.'); mostrarHoy(); }
      })]);
  }
  if (!sesion) {
    const proxima = dias.find((d) => d.dia === proximoEntreno(dias, hoy));
    return bloque('Hoy descansas', proxima ? `Tu próximo entreno es el ${etiqueta(proxima.dia).toLowerCase()}: ${gruposDe(proxima)}.` : 'Recupera energía.',
      [botonAccion('Ver mi rutina', 'secundario', () => cambiarPanel('rutina'))], proxima ? listaHoy(proxima) : null);
  }
  const cuanto = `${plural(sesion.ejercicios.length, 'ejercicio', 'ejercicios')} y ${plural(totalSeries(sesion), 'serie', 'series')}.`;
  if (hecho) {
    return bloque('Entreno de hoy completado', `Hiciste ${gruposDe(sesion)}: ${cuanto}`,
      [botonAccion('Ver mi progreso', 'primario', () => cambiarPanel('progreso')), botonAccion('Repetir entreno', 'secundario', () => iniciarEntreno(sesion))],
      listaHoy(sesion));
  }
  return bloque(`Hoy toca ${gruposDe(sesion)}`, `${cuanto} Toca un ejercicio para ver cómo se hace.`,
    [botonAccion([icono('reproducir'), 'Empezar entreno'], 'primario grande', () => iniciarEntreno(sesion)),
      botonAccion('Ver rutina completa', 'secundario grande', () => cambiarPanel('rutina'))],
    listaHoy(sesion));
}

// ------------------------------------------------------ pendiente con el gimnasio
/** Una línea que lleva a su sección. */
function lineaResumen(rotulo, valor, detalle, tono, destino) {
  const boton = el('button', { type: 'button', class: `linea ${tono}`.trim() },
    el('span', { class: 'linea-texto' }, el('span', {}, rotulo), el('b', {}, valor), detalle ? el('small', {}, detalle) : null), icono('siguiente'));
  boton.addEventListener('click', () => cambiarPanel('gimnasio', destino));
  return el('li', {}, boton);
}

function lineasGimnasio(g) {
  const m = g.membresia;
  const clase = g.clases.find((c) => c.reservada);
  const cerca = m.dias !== null && m.dias <= 7;
  return [
    lineaResumen('Membresía', MEMBRESIA[m.estado], m.hasta ? `${textoVence(m.dias)[0].toUpperCase()}${textoVence(m.dias).slice(1)}` : 'Pregunta en la recepción', cerca ? 'alerta' : '', '#gim-cuenta'),
    lineaResumen('Próxima clase', clase ? clase.nombre : 'Sin reservas', clase ? fechaHora(clase.inicio) : 'Mira las clases con lugar', '', '#gim-clases'),
    lineaResumen('Visitas este mes', g.visitas.este_mes, `${g.visitas.mes_anterior} el mes pasado`, '', '#gim-cuenta'),
    lineaResumen('Mensajes', g.sin_leer ? plural(g.sin_leer, 'mensaje nuevo', 'mensajes nuevos') : 'Nada nuevo', g.sin_leer ? 'Ábrelos para leerlos' : 'Escríbele a tu entrenador', g.sin_leer ? 'nuevo' : '', '#gim-mensajes'),
  ];
}

/** Pinta la pantalla. Si una parte falla, las demás se ven igual. */
async function mostrarHoy() {
  const [rutina, progreso, gimnasio] = await Promise.allSettled([api('/rutina'), api(`/progreso?limite=${REGISTROS_SEMANA}`), api('/gimnasio')]);
  if (!estado.socio) return; // salió mientras cargaba
  if (rutina.reason?.estado === 401) { manejarError(rutina.reason); return; }
  const dias = rutina.value?.dias ?? [];
  const stats = calcularEstadisticas(progreso.value?.registros ?? [], new Set(dias.map((d) => d.dia)), estado.socio.objetivo);
  const fecha = stats.hoy.toLocaleDateString('es', { weekday: 'long', day: 'numeric', month: 'long' });
  $('#hoy-titulo').textContent = `Hola, ${estado.socio.nombre.split(' ')[0]}`;
  $('#hoy-fecha').textContent = `Hoy es ${fecha}.${stats.semanaMeta ? ` Llevas ${stats.semanaHechos} de ${stats.semanaMeta} entrenos esta semana.` : ''}`;
  $('#hoy-semana').hidden = !dias.length;
  $('#hoy-semana').replaceChildren(...tiraSemana(dias, stats, (dia) => cambiarPanel('rutina', `#dia-${dia}`)));
  $('#hoy-entreno').replaceChildren(...(rutina.value
    ? entrenoDeHoy(dias, stats.completados.has(aISO(stats.hoy))).filter(Boolean)
    : [el('h3', {}, 'No se pudo cargar tu rutina'), el('p', { class: 'suave' }, 'Revisa tu conexión e inténtalo otra vez.'),
      el('div', { class: 'hoy-acciones' }, botonAccion('Reintentar', 'secundario', mostrarHoy))]));
  $('#hoy-gimnasio').hidden = !gimnasio.value;
  if (!gimnasio.value) return;
  $('#hoy-lineas').replaceChildren(...lineasGimnasio(gimnasio.value));
  marcarSinLeer(gimnasio.value.sin_leer);
}
