'use strict';
/* GymCoach AI – nutrición: estimación orientativa de calorías, macros, agua y reparto por
 * comidas (la calcula el servidor con Mifflin-St Jeor). No es un plan de dieta.
 * Usa utilidades globales de app.js. */

const CLAVE_SEXO = 'gymcoach.sexo';
const SEXOS = ['hombre', 'mujer', 'no_indicar'];
const miles = (n) => new Intl.NumberFormat('es').format(n);
const decimal = (n) => String(n).replace('.', ',');

function sexoGuardado() {
  try { const valor = localStorage.getItem(CLAVE_SEXO); return SEXOS.includes(valor) ? valor : 'no_indicar'; }
  catch { return 'no_indicar'; }
}

function marcarSexo(sexo) {
  for (const boton of $$('#nutri-sexo button')) boton.setAttribute('aria-pressed', String(boton.dataset.sexo === sexo));
}

const MACROS = [
  { clave: 'proteina', rotulo: 'Proteína', clase: 'proteina' },
  { clave: 'carbohidratos', rotulo: 'Carbohidratos', clase: 'carbos' },
  { clave: 'grasa', rotulo: 'Grasa', clase: 'grasa' },
];

/** Anillo con el reparto de macros. */
function anilloMacros(datos) {
  const radio = 52, circunferencia = 2 * Math.PI * radio;
  const dibujo = svg('svg', { viewBox: '0 0 140 140', class: 'anillo-macros', role: 'img',
    'aria-label': MACROS.map((m) => `${m.rotulo} ${datos[m.clave].porcentaje} %`).join(', ') });
  dibujo.append(svg('circle', { class: 'anillo-fondo', cx: '70', cy: '70', r: String(radio) }));
  let acumulado = 0;
  for (const m of MACROS) {
    const largo = (datos[m.clave].porcentaje / 100) * circunferencia;
    dibujo.append(svg('circle', {
      class: `tramo ${m.clase}`, cx: '70', cy: '70', r: String(radio), transform: 'rotate(-90 70 70)',
      'stroke-dasharray': `${Math.max(largo - 2, 0)} ${circunferencia}`, 'stroke-dashoffset': String(-acumulado),
    }));
    acumulado += largo;
  }
  dibujo.append(svg('text', { class: 'anillo-cifra', x: '70', y: '70', 'text-anchor': 'middle' }, miles(datos.calorias_objetivo)),
    svg('text', { class: 'anillo-unidad', x: '70', y: '88', 'text-anchor': 'middle' }, 'kcal / día'));
  return dibujo;
}

function textoObjetivo(datos) {
  const ajuste = datos.ajuste_porcentaje;
  if (!ajuste) return `Igual a tu mantenimiento (${miles(datos.mantenimiento)} kcal) para ${etiqueta(estado.socio.objetivo).toLowerCase()}.`;
  const sentido = ajuste < 0 ? 'menos' : 'más';
  return `${Math.abs(ajuste)} % ${sentido} que tu mantenimiento (${miles(datos.mantenimiento)} kcal) para ${etiqueta(estado.socio.objetivo).toLowerCase()}.`;
}

/** Barra de porcentaje dibujada en SVG (el CSP no permite estilos en línea). */
function barraMacro(porcentaje) {
  const barra = svg('svg', { viewBox: '0 0 100 6', preserveAspectRatio: 'none', class: 'macro-barra', 'aria-hidden': 'true' });
  barra.append(svg('rect', { class: 'fondo', x: '0', y: '0', width: '100', height: '6', rx: '3' }),
    svg('rect', { class: 'relleno', x: '0', y: '0', width: String(Math.max(porcentaje, 3)), height: '6', rx: '3' }));
  return barra;
}

function tarjetaMacro(m, datos) {
  const macro = datos[m.clave];
  return el('article', { class: `macro ${m.clase}` },
    el('span', { class: 'macro-rotulo' }, m.rotulo),
    el('b', {}, `${macro.gramos} g`),
    el('span', { class: 'macro-detalle' }, `${miles(macro.kcal)} kcal · ${macro.porcentaje} %`),
    barraMacro(macro.porcentaje));
}

function tarjetaComida(c) {
  return el('article', { class: 'comida' },
    el('div', { class: 'comida-cabecera' }, el('h4', {}, c.nombre),
      el('span', {}, `${miles(c.kcal)} kcal · ${c.proteina_g} g de proteína`)),
    el('ul', {}, c.ejemplos.map((e) => el('li', {}, e))));
}

function pintarNutricion(datos) {
  const detalle = (rotulo, valor) => el('div', {}, el('span', {}, rotulo), el('b', {}, valor));
  $('#nutri-contenido').replaceChildren(
    el('section', { class: 'tarjeta nutri-resumen' },
      anilloMacros(datos),
      el('div', { class: 'nutri-texto' },
        el('h3', {}, 'Tu objetivo diario'),
        el('p', {}, textoObjetivo(datos)),
        el('div', { class: 'nutri-datos' },
          detalle('Metabolismo basal', `${miles(datos.metabolismo_basal)} kcal`),
          detalle('Agua', `${decimal(datos.agua_litros)} L (${decimal(datos.agua_litros_entreno)} L al entrenar)`)))),
    el('div', { class: 'macros' }, MACROS.map((m) => tarjetaMacro(m, datos))),
    el('section', { class: 'tarjeta' },
      el('h3', {}, 'Cómo repartirlo en el día'),
      el('div', { class: 'comidas' }, datos.comidas.map(tarjetaComida))),
    el('details', { class: 'tarjeta nutri-como' },
      el('summary', {}, '¿Cómo se calcula?'),
      el('p', {}, `Metabolismo basal con la fórmula de Mifflin-St Jeor (peso, altura, edad y sexo): ${miles(datos.metabolismo_basal)} kcal. `
        + `Se multiplica por ${decimal(datos.factor_actividad)} según tus días de entreno a la semana, y se ajusta a tu objetivo. `
        + 'La proteína se calcula por kilo de peso, la grasa ronda el 25 % de las calorías y el resto son carbohidratos.')),
    el('ul', { class: 'nutri-notas' }, datos.notas.map((n) => el('li', {}, n))));
}

async function cargarNutricion() {
  const sexo = sexoGuardado();
  marcarSexo(sexo);
  try {
    const datos = await api(`/nutricion?sexo=${sexo}`);
    pintarNutricion(datos);
    diario.objetivo = datos; // el diario compara lo consumido con este objetivo
    cargarDiario();
  } catch (error) { manejarError(error); }
}

document.addEventListener('DOMContentLoaded', () => {
  for (const boton of $$('#nutri-sexo button')) {
    boton.addEventListener('click', () => {
      try { localStorage.setItem(CLAVE_SEXO, boton.dataset.sexo); } catch { /* sin almacenamiento: no se recuerda */ }
      cargarNutricion();
    });
  }
});
