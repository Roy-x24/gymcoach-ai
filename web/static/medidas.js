'use strict';
/* GymCoach AI – medidas corporales y fotos de progreso (Mi progreso).
 * Las fotos se reducen en el navegador (se pierde el EXIF, incluida la ubicación) y se guardan
 * solo en el equipo que corre el servidor. Usa utilidades globales de app.js. */

const CAMPOS_MEDIDAS = [
  { clave: 'cintura_cm', rotulo: 'Cintura', unidad: 'cm' },
  { clave: 'pecho_cm', rotulo: 'Pecho', unidad: 'cm' },
  { clave: 'brazo_cm', rotulo: 'Brazo', unidad: 'cm' },
  { clave: 'muslo_cm', rotulo: 'Muslo', unidad: 'cm' },
  { clave: 'grasa_pct', rotulo: '% de grasa', unidad: '%' },
];
const LADO_MAX_FOTO = 1280;
const CALIDAD_FOTO = 0.85;
const estadoMedidas = { medidas: [], campo: 'cintura_cm', fotos: [] };

const decimales = (n) => String(Math.round(n * 10) / 10).replace('.', ',');

// ------------------------------------------------------------------------- medidas
function graficoMedida(contenedor, puntos, unidad) {
  if (puntos.length < 2) {
    contenedor.replaceChildren(el('div', { class: 'vacio compacto' },
      el('p', {}, puntos.length ? 'Guarda otra medición para ver la curva.' : 'Guarda tus medidas y aquí verás la evolución.')));
    return;
  }
  const ancho = 520, alto = 170, margen = { x: 40, arriba: 12, abajo: 22 };
  const valores = puntos.map((p) => p.valor);
  const minimo = Math.min(...valores) - 0.5, maximo = Math.max(...valores) + 0.5;
  const x = (i) => margen.x + (i * (ancho - margen.x - 10)) / (puntos.length - 1);
  const y = (v) => margen.arriba + ((maximo - v) * (alto - margen.arriba - margen.abajo)) / (maximo - minimo);
  const dibujo = svg('svg', { viewBox: `0 0 ${ancho} ${alto}`, 'aria-hidden': 'true' });
  for (const v of [maximo, (maximo + minimo) / 2, minimo]) {
    dibujo.append(svg('line', { class: 'rejilla', x1: margen.x, x2: ancho - 10, y1: y(v), y2: y(v) }), svg('text', { x: 2, y: y(v) + 4 }, decimales(v)));
  }
  dibujo.append(svg('polyline', { class: 'linea', points: puntos.map((p, i) => `${x(i)},${y(p.valor)}`).join(' ') }));
  puntos.forEach((p, i) => dibujo.append(svg('circle', { class: 'punto', cx: x(i), cy: y(p.valor), r: 3.5 })));
  dibujo.append(svg('text', { x: margen.x, y: alto - 4 }, puntos[0].fecha),
    svg('text', { x: ancho - 10, y: alto - 4, 'text-anchor': 'end' }, puntos[puntos.length - 1].fecha));
  contenedor.replaceChildren(dibujo);
  contenedor.setAttribute('aria-label', `Evolución (${unidad})`);
}

function pintarMedidas({ medidas, imc }) {
  estadoMedidas.medidas = medidas;
  const campo = CAMPOS_MEDIDAS.find((c) => c.clave === estadoMedidas.campo);
  const puntos = [...medidas].reverse().filter((m) => m[campo.clave] != null).map((m) => ({ fecha: m.fecha, valor: m[campo.clave] }));
  const cambio = puntos.length >= 2 ? puntos[puntos.length - 1].valor - puntos[0].valor : null;

  $('#medidas-botones').replaceChildren(...CAMPOS_MEDIDAS.map((c) => {
    const boton = el('button', { type: 'button', 'aria-pressed': String(c.clave === estadoMedidas.campo) }, c.rotulo);
    boton.addEventListener('click', () => { estadoMedidas.campo = c.clave; pintarMedidas({ medidas, imc }); });
    return boton;
  }));
  $('#medidas-resumen').replaceChildren(
    el('div', {}, el('b', {}, decimales(imc)), el('span', {}, 'IMC (solo una referencia)')),
    el('div', {}, el('b', {}, puntos.length ? `${decimales(puntos[puntos.length - 1].valor)} ${campo.unidad}` : '—'), el('span', {}, `${campo.rotulo} actual`)),
    el('div', {}, el('b', {}, cambio === null ? '—' : `${cambio > 0 ? '+' : ''}${decimales(cambio)} ${campo.unidad}`), el('span', {}, 'Cambio desde el inicio')));
  graficoMedida($('#medidas-grafico'), puntos, campo.unidad);
}

async function cargarMedidas() {
  try { pintarMedidas(await api('/medidas')); } catch (error) { manejarError(error); }
}

async function guardarMedidas() {
  const cuerpo = { fecha: $('#medidas-fecha').value };
  for (const c of CAMPOS_MEDIDAS) {
    const valor = $(`#medidas-${c.clave}`).value;
    if (valor !== '') cuerpo[c.clave] = Number(valor);
  }
  if (Object.keys(cuerpo).length === 1) { avisar('Escribe al menos una medida.', true); return; }
  if (await conBoton($('#form-medidas button[type=submit]'), () => api('/medidas', { metodo: 'POST', cuerpo }))) {
    avisar('Medidas guardadas.');
    for (const c of CAMPOS_MEDIDAS) $(`#medidas-${c.clave}`).value = '';
    cargarMedidas();
  }
}

// --------------------------------------------------------------------------- fotos
/** Reduce la imagen y la convierte a JPEG (quita el EXIF y limita el tamaño). */
async function prepararFoto(archivo) {
  const imagen = await createImageBitmap(archivo);
  const escala = Math.min(1, LADO_MAX_FOTO / Math.max(imagen.width, imagen.height));
  const lienzo = document.createElement('canvas');
  lienzo.width = Math.round(imagen.width * escala);
  lienzo.height = Math.round(imagen.height * escala);
  lienzo.getContext('2d').drawImage(imagen, 0, 0, lienzo.width, lienzo.height);
  return new Promise((resolver, rechazar) => lienzo.toBlob((b) => (b ? resolver(b) : rechazar(new Error('No pude procesar la foto.'))), 'image/jpeg', CALIDAD_FOTO));
}

async function subirFoto(archivo) {
  const blob = await prepararFoto(archivo);
  const respuesta = await fetch(`/api/fotos?fecha=${hoyISO()}`, {
    method: 'POST', credentials: 'same-origin', body: blob,
    headers: { 'X-Requested-With': 'gymcoach', 'Content-Type': 'image/jpeg', ...cabeceraDemo() },
  });
  if (!respuesta.ok) {
    let detalle = 'No pude subir la foto.';
    try { detalle = (await respuesta.json()).detail ?? detalle; } catch { /* sin cuerpo */ }
    throw new Error(detalle);
  }
}

function miniatura(foto) {
  const imagen = el('img', { src: `/api/fotos/${foto.id}`, alt: `Foto del ${foto.fecha}`, loading: 'lazy' });
  const boton = el('button', { type: 'button', class: 'foto', title: `Foto del ${foto.fecha}` }, imagen, el('span', {}, foto.fecha));
  boton.addEventListener('click', () => abrirFotos(foto.id));
  return boton;
}

async function cargarFotos() {
  try {
    const { fotos } = await api('/fotos');
    estadoMedidas.fotos = fotos;
    $('#fotos-galeria').replaceChildren(...(fotos.length ? fotos.map(miniatura)
      : [el('p', { class: 'suave' }, 'Aún no hay fotos. Sube una hoy y compárala dentro de unas semanas.')]));
    $('#boton-comparar').hidden = fotos.length < 1;
  } catch (error) { manejarError(error); }
}

function pintarComparacion() {
  const columnas = ['a', 'b'].map((lado) => {
    const id = Number($(`#fotos-${lado}`).value);
    const foto = estadoMedidas.fotos.find((f) => f.id === id);
    const borrar = el('button', { type: 'button', class: 'boton secundario compacto' }, 'Borrar esta foto');
    borrar.addEventListener('click', async () => {
      if (!window.confirm('¿Borrar esta foto? No se puede deshacer.')) return;
      if (await conBoton(borrar, () => api(`/fotos/${id}`, { metodo: 'DELETE' }))) {
        avisar('Foto borrada.');
        await cargarFotos();
        if (estadoMedidas.fotos.length) abrirFotos(estadoMedidas.fotos[0].id); else $('#dialogo-fotos').close();
      }
    });
    return el('figure', { class: 'comparar-foto' },
      foto ? el('img', { src: `/api/fotos/${foto.id}`, alt: `Foto del ${foto.fecha}` }) : null,
      el('figcaption', {}, foto ? foto.fecha : ''), foto ? borrar : null);
  });
  $('#fotos-comparar').replaceChildren(...columnas);
}

function abrirFotos(idA) {
  const fotos = estadoMedidas.fotos;
  if (!fotos.length) return;
  const opciones = () => fotos.map((f) => el('option', { value: String(f.id) }, f.fecha));
  $('#fotos-a').replaceChildren(...opciones());
  $('#fotos-b').replaceChildren(...opciones());
  $('#fotos-a').value = String(idA ?? fotos[fotos.length - 1].id);
  $('#fotos-b').value = String(fotos[0].id);
  pintarComparacion();
  abrirDialogo($('#dialogo-fotos'));
}

function pintarMedidasYFotos() {
  $('#medidas-fecha').value ||= hoyISO();
  $('#medidas-fecha').max = hoyISO();
  cargarMedidas();
  cargarFotos();
}

document.addEventListener('DOMContentLoaded', () => {
  $('#form-medidas').addEventListener('submit', (e) => { e.preventDefault(); guardarMedidas(); });
  $('#foto-archivo').addEventListener('change', async (e) => {
    const [archivo] = e.target.files;
    e.target.value = '';
    if (!archivo) return;
    try { await subirFoto(archivo); avisar('Foto guardada solo en tu equipo.'); cargarFotos(); }
    catch (error) { avisar(error.message, true); }
  });
  $('#boton-comparar').addEventListener('click', () => abrirFotos(null));
  $('#fotos-a').addEventListener('change', pintarComparacion);
  $('#fotos-b').addEventListener('change', pintarComparacion);
});
