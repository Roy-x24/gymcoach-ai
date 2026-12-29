'use strict';
/* GymCoach AI – demos animadas de cada ejercicio.
 * Una figura articulada (vista lateral o frontal) se mueve con cinemática inversa: manos y pies
 * quedan fijos donde deben (suelo, barra, banco) y codos y rodillas se doblan solos.
 * Todo es SVG creado con nodos (sin HTML ni estilos en línea, CSP). Usa `svg` y `el` de app.js. */

// ------------------------------------------------------------------ geometría
// Ángulos en grados medidos desde «hacia abajo»: 0 = abajo, 90 = adelante (derecha), 180 = arriba, −90 = atrás.
const SUELO = 118;
const LARGO = { tronco: 36, hombro: 33, cuello: 4, cabeza: 7, brazo: 21, antebrazo: 19, muslo: 26, tibia: 26 };
const RAD = Math.PI / 180;

const desde = ([x, y], largo, angulo) => [x + largo * Math.sin(angulo * RAD), y + largo * Math.cos(angulo * RAD)];
const anguloEntre = ([x1, y1], [x2, y2]) => Math.atan2(x2 - x1, y2 - y1) / RAD;
const mezcla = (a, b, t) => a + (b - a) * t;
const mezclaPunto = (p, q, t) => [mezcla(p[0], q[0], t), mezcla(p[1], q[1], t)];

/** Cinemática inversa de dos segmentos. `giro` (±1) elige hacia qué lado se dobla la articulación. */
function cadena(origen, destino, l1, l2, giro) {
  const distancia = Math.min(Math.hypot(destino[0] - origen[0], destino[1] - origen[1]), l1 + l2 - 0.01);
  const coseno = (l1 * l1 + distancia * distancia - l2 * l2) / (2 * l1 * Math.max(distancia, 0.01));
  const alfa = Math.acos(Math.min(1, Math.max(-1, coseno))) / RAD;
  const medio = desde(origen, l1, anguloEntre(origen, destino) + giro * alfa);
  return [medio, desde(medio, l2, anguloEntre(medio, destino))];
}

// ---------------------------------------------------------------------- cuerpo
/** Cuerpo a partir de la pelvis y la inclinación del tronco. Índice 0 = extremidad cercana, 1 = lejana. */
function cuerpo(pelvis, tronco, vista = 'lado') {
  const cuello = desde(pelvis, LARGO.tronco, tronco);
  const f = {
    vista, pelvis, cuello, cabeza: desde(cuello, LARGO.cuello + LARGO.cabeza, tronco),
    brazos: [], piernas: [], props: [],
  };
  if (vista === 'frente') {
    const hombro = desde(pelvis, LARGO.hombro, tronco);
    f.hombros = [[hombro[0] + 8, hombro[1]], [hombro[0] - 8, hombro[1]]];
    f.caderas = [[pelvis[0] + 5, pelvis[1]], [pelvis[0] - 5, pelvis[1]]];
  } else {
    const hombro = desde(pelvis, LARGO.hombro, tronco);
    f.hombros = [hombro, [hombro[0] - 2, hombro[1] - 1]];
    f.caderas = [pelvis, [pelvis[0] - 2, pelvis[1] - 1]];
  }
  return f;
}
/** Cuerpo cuya línea hombro–pies es recta (flexiones, plancha, escaladores). */
function cuerpoRecto(hombro, pies) {
  const tronco = anguloEntre(pies, hombro);
  return cuerpo(desde(hombro, LARGO.hombro, tronco - 180), tronco);
}

const brazo = (f, i, destino, giro) => { f.brazos[i] = cadena(f.hombros[i], destino, LARGO.brazo, LARGO.antebrazo, giro); };
const pierna = (f, i, destino, giro) => { f.piernas[i] = cadena(f.caderas[i], destino, LARGO.muslo, LARGO.tibia, giro); };
function brazoAng(f, i, a1, a2) { const codo = desde(f.hombros[i], LARGO.brazo, a1); f.brazos[i] = [codo, desde(codo, LARGO.antebrazo, a2)]; }
function piernaAng(f, i, a1, a2) { const rodilla = desde(f.caderas[i], LARGO.muslo, a1); f.piernas[i] = [rodilla, desde(rodilla, LARGO.tibia, a2)]; }
const brazos = (f, destino, giro) => { brazo(f, 0, destino, giro); brazo(f, 1, [destino[0] - 2, destino[1] - 1], giro); };
const piernas = (f, destino, giro = 1) => { pierna(f, 0, destino, giro); pierna(f, 1, [destino[0] - 3, destino[1]], giro); };
const brazosAng = (f, a1, a2) => { brazoAng(f, 0, a1, a2); brazoAng(f, 1, a1, a2); };
const piernasAng = (f, a1, a2) => { piernaAng(f, 0, a1, a2); piernaAng(f, 1, a1, a2); };
const espejoBrazos = (f, a1, a2) => { brazoAng(f, 0, a1, a2); brazoAng(f, 1, -a1, -a2); };
const espejoPiernas = (f, a1, a2) => { piernaAng(f, 0, a1, a2); piernaAng(f, 1, -a1, -a2); };
const hombro = (f) => f.hombros[0];
const mano = (f, i = 0) => f.brazos[i][1];
const pie = (f, i = 0) => f.piernas[i][1];
const DE_PIE = [102, SUELO];
function dePie(pelvis, tronco, giro = 1) { const f = cuerpo(pelvis, tronco); piernas(f, DE_PIE, giro); return f; }

// -------------------------------------------------------------------- accesorios
const prop = (f, tipo, datos) => f.props.push({ tipo, ...datos });
const mancuernas = (f) => f.brazos.forEach(([, m], i) => prop(f, 'mancuerna', { c: m, atras: i === 1 && f.vista !== 'frente' }));
const discoBarra = (f, c) => prop(f, 'disco', { c, r: 10 });
const kettlebell = (f, c) => prop(f, 'kettlebell', { c });
const cable = (f, a, b) => prop(f, 'cable', { a, b });
const banda = (f, a, b) => prop(f, 'banda', { a, b });
const linea = (f, a, b) => prop(f, 'linea', { a, b });
const caja = (f, x, y, w, h) => prop(f, 'caja', { x, y, w, h });
function banco(f, x1, x2, y) { caja(f, x1, y, x2 - x1, 6); linea(f, [x1 + 6, y + 6], [x1 + 6, SUELO]); linea(f, [x2 - 6, y + 6], [x2 - 6, SUELO]); }
function asiento(f, x, y, respaldo = 180) {
  caja(f, x - 14, y, 28, 5);
  linea(f, [x, y + 5], [x, SUELO]);
  if (respaldo !== null) linea(f, [x - 12, y], desde([x - 12, y], 42, respaldo));
}

// ------------------------------------------------------------------ movimientos
// Cada uno recibe t ∈ [0, 1] (0 = posición inicial, 1 = final) y la variante, y devuelve la figura.
const MOVIMIENTOS = {
  sentadilla(t, v) {
    const f = dePie([100 - 16 * t, 66 + 27 * t], 180 - 38 * t);
    const h = hombro(f);
    if (v === 'barra') { brazos(f, [h[0] - 3, h[1] - 2], 1); discoBarra(f, [h[0] - 1, h[1] - 5]); }
    else if (v === 'goblet') { brazos(f, [h[0] + 12, h[1] + 10], -1); kettlebell(f, mano(f)); }
    else brazosAng(f, 88, 90);
    return f;
  },
  prensa(t) {
    const f = cuerpo([80, 96], 222);
    caja(f, 60, 100, 36, 5);
    linea(f, [66, 100], desde([66, 100], 46, 222));
    const apoyo = desde(f.pelvis, 50 - 21 * t, 118);
    piernas(f, apoyo, -1);
    linea(f, desde(apoyo, 14, 28), desde(apoyo, 14, 208));
    linea(f, desde(apoyo, 3, 118), [150, SUELO]);
    brazos(f, [f.pelvis[0] + 6, f.pelvis[1] + 3], -1);
    return f;
  },
  zancada(t) {
    const f = cuerpo([98, 64 + 24 * t], 180);
    pierna(f, 0, [126, SUELO], 1);
    pierna(f, 1, [72, SUELO], 1);
    brazosAng(f, 2, 0);
    mancuernas(f);
    return f;
  },
  pesoMuerto(t) {
    const f = dePie([100 - 18 * t, 66 + 7 * t], 180 - 82 * t);
    brazosAng(f, 0, 0);
    discoBarra(f, mano(f));
    return f;
  },
  swing(t) {
    const f = dePie([100 - 14 * t, 66 + 9 * t], 180 - 70 * t);
    const a = mezcla(92, -16, t);
    brazosAng(f, a, a);
    kettlebell(f, mano(f));
    return f;
  },
  pressBanco(t, v) {
    const f = cuerpo([72, 86], 90);
    banco(f, 54, 128, 92);
    piernas(f, [46, SUELO], -1);
    const h = hombro(f);
    const destino = mezclaPunto([h[0] - 6, h[1] - 38], [h[0] - 18, h[1] - 8], t);
    brazos(f, destino, 1);
    if (v === 'barra') discoBarra(f, mano(f)); else mancuernas(f);
    return f;
  },
  pressFrances(t) {
    const f = cuerpo([72, 86], 90);
    banco(f, 54, 128, 92);
    piernas(f, [46, SUELO], -1);
    brazosAng(f, 172, mezcla(178, 92, t));
    discoBarra(f, mano(f));
    return f;
  },
  pressPechoMaquina(t) {
    const f = cuerpo([78, 96], 180);
    asiento(f, 78, 100);
    piernas(f, [104, SUELO], 1);
    const h = hombro(f);
    brazos(f, mezclaPunto([h[0] + 10, h[1] + 4], [h[0] + 39, h[1] + 2], t), -1);
    f.brazos.forEach(([, m]) => linea(f, [m[0], m[1] - 6], [m[0], m[1] + 6]));
    return f;
  },
  flexion(t) {
    const manos = [132, SUELO];
    const f = cuerpoRecto([128 + 3 * t, SUELO - mezcla(37, 15, t)], [50, SUELO]);
    piernas(f, [53, SUELO], 1);
    brazos(f, manos, -1);
    return f;
  },
  pike(t) {
    const f = cuerpo([90, mezcla(58, 64, t)], mezcla(50, 60, t));
    piernas(f, [62, SUELO], -1);
    brazos(f, [124, SUELO], -1);
    return f;
  },
  remoBarra(t) {
    const f = dePie([92, 70], 112);
    const h = hombro(f);
    brazos(f, mezclaPunto([h[0] + 1, h[1] + 38], [f.pelvis[0] + 12, f.pelvis[1] + 2], t), -1);
    discoBarra(f, mano(f));
    return f;
  },
  remoUnaMano(t) {
    const f = cuerpo([76, 74], 100);
    banco(f, 104, 150, 92);
    pierna(f, 0, [80, SUELO], 1);
    pierna(f, 1, [70, SUELO], 1);
    const h = hombro(f);
    brazo(f, 1, [h[0] + 6, 92], -1);
    brazo(f, 0, mezclaPunto([h[0] + 1, h[1] + 37], [f.pelvis[0] + 14, f.pelvis[1] - 2], t), -1);
    mancuernas(f);
    f.props = f.props.filter((p) => !(p.tipo === 'mancuerna' && p.atras));
    return f;
  },
  remoBanda(t) {
    const f = cuerpo([74, 112], 182);
    piernasAng(f, 92, 92);
    const h = hombro(f);
    brazos(f, mezclaPunto([h[0] + 38, h[1] + 6], [h[0] + 10, h[1] + 12], t), 1);
    banda(f, mano(f), pie(f));
    return f;
  },
  jalon(t) {
    const f = cuerpo([94, 94], 176);
    asiento(f, 94, 98, null);
    piernas(f, [120, SUELO], 1);
    const h = hombro(f);
    const agarre = mezclaPunto([h[0] + 6, h[1] - 38], [h[0] + 8, h[1] - 4], t);
    brazos(f, agarre, 1);
    linea(f, [agarre[0] - 14, agarre[1]], [agarre[0] + 14, agarre[1]]);
    cable(f, agarre, [agarre[0], 6]);
    return f;
  },
  dominada(t) {
    // Barra alta y rodillas dobladas hacia atrás: colgado con los brazos estirados los pies no tocan el suelo.
    const agarre = [101, 8];
    const alturaHombro = mezcla(agarre[1] + 39, agarre[1] + 10, t);
    const f = cuerpo([97, alturaHombro + LARGO.hombro], 180);
    linea(f, [64, 6], [136, 6]);
    brazos(f, agarre, -1);
    piernasAng(f, 18, -78);
    return f;
  },
  pressHombro(t, v) {
    const sentado = v === 'maquina';
    const f = sentado ? cuerpo([96, 96], 180) : dePie([100, 66], 180);
    if (sentado) { asiento(f, 96, 100); piernas(f, [122, SUELO], 1); }
    const h = hombro(f);
    brazos(f, mezclaPunto([h[0] + 7, h[1] - 3], [h[0] + 2, h[1] - 39], t), -1);
    if (sentado) f.brazos.forEach(([, m]) => linea(f, [m[0] - 6, m[1]], [m[0] + 6, m[1]])); else mancuernas(f);
    return f;
  },
  elevacionLateral(t) {
    const f = cuerpo([100, 66], 180, 'frente');
    espejoPiernas(f, 3, 1);
    const a = mezcla(10, 86, t);
    espejoBrazos(f, a, a + 6);
    mancuernas(f);
    return f;
  },
  curl(t, v) {
    const f = dePie([100, 66], 180);
    brazosAng(f, 4, mezcla(6, 152, t));
    if (v === 'banda') banda(f, mano(f), pie(f));
    else if (v === 'barra') discoBarra(f, mano(f));
    else mancuernas(f);
    return f;
  },
  extensionTriceps(t) {
    const f = dePie([96, 66], 172);
    brazosAng(f, 12, mezcla(104, 6, t));
    linea(f, [150, 8], [150, SUELO]);
    cable(f, mano(f), [150, 22]);
    return f;
  },
  fondos(t) {
    const f = cuerpo([84, mezcla(78, 98, t)], 178);
    banco(f, 40, 80, 84);
    brazos(f, [76, 84], 1);
    piernas(f, [140, SUELO], -1);
    return f;
  },
  plancha(t) {
    const codo = [124, SUELO];
    const f = cuerpoRecto([124, SUELO - LARGO.brazo - 0.8 * t], [50, SUELO]);
    piernas(f, [53, SUELO], 1);
    f.brazos = [[codo, [142, SUELO]], [[codo[0] - 2, SUELO], [140, SUELO]]];
    return f;
  },
  superman(t) {
    const f = cuerpo([90, 112], 90 + 14 * t);
    piernasAng(f, -90 - 12 * t, -90 - 12 * t);
    brazosAng(f, 92 + 16 * t, 92 + 16 * t);
    return f;
  },
  crunch(t) {
    const f = cuerpo([84, 112], 90 + 32 * t);
    piernas(f, [58, SUELO - 1], -1);
    const c = f.cabeza;
    brazos(f, [c[0] - 3, c[1] + 2], 1);
    return f;
  },
  elevacionPiernas(t) {
    const f = cuerpo([92, 112], 90);
    const a = mezcla(-92, -172, t);
    piernasAng(f, a, a);
    brazosAng(f, -88, -88);
    return f;
  },
  giroRuso(t) {
    const f = cuerpo([92, 112], 206);
    piernasAng(f, 128, 64);
    const h = hombro(f);
    brazos(f, [h[0] + mezcla(12, 26, t), h[1] + mezcla(18, 10, t)], -1);
    kettlebell(f, mano(f));
    return f;
  },
  puente(t) {
    const espalda = [130, SUELO - 5];
    const altura = mezcla(SUELO - 7, 88, t);
    const pelvis = [espalda[0] - Math.sqrt(Math.max(LARGO.hombro ** 2 - (espalda[1] - altura) ** 2, 0)), altura];
    const f = cuerpo(pelvis, anguloEntre(pelvis, espalda));
    piernas(f, [66, SUELO], -1);
    brazosAng(f, -90, -90);
    return f;
  },
  hipThrust(t) {
    const espalda = [134, 86];
    const altura = mezcla(110, 86, t);
    const pelvis = [espalda[0] - Math.sqrt(Math.max(LARGO.hombro ** 2 - (espalda[1] - altura) ** 2, 0)), altura];
    const f = cuerpo(pelvis, anguloEntre(pelvis, espalda));
    banco(f, 130, 172, 88);
    piernas(f, [72, SUELO], -1);
    brazos(f, [pelvis[0] + 2, pelvis[1] - 6], 1);
    discoBarra(f, [pelvis[0], pelvis[1] - 9]);
    return f;
  },
  patada(t) {
    const f = cuerpo([100, 66], 166);
    pierna(f, 1, [102, SUELO], 1);
    piernaAng(f, 0, mezcla(4, -42, t), mezcla(8, -16, t));
    brazos(f, [138, 60], -1);
    linea(f, [150, 8], [150, SUELO]);
    cable(f, pie(f), [150, 112]);
    return f;
  },
  cruce(t) {
    const f = cuerpo([100, 66], 180, 'frente');
    espejoPiernas(f, 6, 3);
    espejoBrazos(f, mezcla(118, 26, t), mezcla(108, -32, t));
    linea(f, [20, 8], [20, SUELO]);
    linea(f, [180, 8], [180, SUELO]);
    cable(f, mano(f, 0), [180, 22]);
    cable(f, mano(f, 1), [20, 22]);
    return f;
  },
  tijera(t) {
    const abierto = mezcla(3, 21, t);
    const salto = 8 * Math.sin(Math.PI * t);
    const altura = SUELO - (LARGO.muslo + LARGO.tibia) * Math.cos(abierto * RAD) - salto;
    const f = cuerpo([100, altura], 180, 'frente');
    espejoPiernas(f, abierto, abierto);
    const a = mezcla(12, 168, t);
    espejoBrazos(f, a, a);
    return f;
  },
  escaladores(t) {
    const f = cuerpoRecto([127, SUELO - 37], [52, SUELO]);
    pierna(f, 0, mezclaPunto([54, SUELO], [100, SUELO - 8], t), 1);
    pierna(f, 1, mezclaPunto([100, SUELO - 8], [54, SUELO], t), 1);
    brazos(f, [130, SUELO], -1);
    return f;
  },
};

// Burpee: varias fases encadenadas; se interpolan figuras completas.
function interpolarFiguras(a, b, t) {
  const m = (p, q) => mezclaPunto(p, q, t);
  return {
    vista: 'lado', props: [], pelvis: m(a.pelvis, b.pelvis), cuello: m(a.cuello, b.cuello), cabeza: m(a.cabeza, b.cabeza),
    hombros: a.hombros.map((h, i) => m(h, b.hombros[i])), caderas: a.caderas.map((c, i) => m(c, b.caderas[i])),
    brazos: a.brazos.map((x, i) => x.map((p, j) => m(p, b.brazos[i][j]))),
    piernas: a.piernas.map((x, i) => x.map((p, j) => m(p, b.piernas[i][j]))),
  };
}
const FASES_BURPEE = (() => {
  const dePieBrazos = () => { const f = dePie([100, 66], 180); brazosAng(f, 4, 2); return f; };
  const agachado = () => { const f = dePie([92, 96], 128); brazos(f, [118, SUELO], -1); return f; };
  const plancha = () => { const f = cuerpoRecto([116, SUELO - 37], [44, SUELO]); piernas(f, [47, SUELO], 1); brazos(f, [118, SUELO], -1); return f; };
  const salto = () => { const f = cuerpo([100, 58], 180); piernasAng(f, 2, -6); brazosAng(f, 172, 176); return f; };
  return [dePieBrazos(), agachado(), plancha(), agachado(), salto(), dePieBrazos()];
})();
MOVIMIENTOS.burpee = (t) => {
  const tramos = FASES_BURPEE.length - 1;
  const i = Math.min(Math.floor(t * tramos), tramos - 1);
  const local = suavizar(t * tramos - i);
  return interpolarFiguras(FASES_BURPEE[i], FASES_BURPEE[i + 1], local);
};

// ----------------------------------------------------------- ejercicio → demo
// [movimiento, variante, segundos por repetición, modo]  (modo «bucle» = no va y vuelve)
const DEMOS = {
  'Flexiones de brazos': ['flexion'],
  'Press de pecho en máquina': ['pressPechoMaquina'],
  'Press con mancuernas en banco': ['pressBanco', 'mancuernas'],
  'Press de banca con barra': ['pressBanco', 'barra'],
  'Cruce de poleas': ['cruce'],
  'Superman en el suelo': ['superman', null, 3],
  'Jalón al pecho en polea': ['jalon'],
  'Remo con mancuerna a una mano': ['remoUnaMano'],
  'Remo con banda elástica': ['remoBanda'],
  'Remo con barra': ['remoBarra'],
  'Dominadas': ['dominada', null, 2.8],
  'Sentadilla con peso corporal': ['sentadilla'],
  'Prensa de piernas': ['prensa'],
  'Sentadilla goblet con kettlebell': ['sentadilla', 'goblet'],
  'Zancadas con mancuernas': ['zancada'],
  'Sentadilla con barra': ['sentadilla', 'barra'],
  'Peso muerto rumano con barra': ['pesoMuerto', null, 2.8],
  'Puente de glúteos': ['puente'],
  'Patada de glúteo en polea': ['patada'],
  'Hip thrust con barra': ['hipThrust'],
  'Press de hombros en máquina': ['pressHombro', 'maquina'],
  'Elevaciones laterales con mancuernas': ['elevacionLateral'],
  'Press militar con mancuernas': ['pressHombro', 'mancuernas'],
  'Flexiones pike': ['pike'],
  'Curl de bíceps con mancuernas': ['curl', 'mancuernas'],
  'Curl de bíceps con banda elástica': ['curl', 'banda'],
  'Curl de bíceps con barra': ['curl', 'barra'],
  'Fondos en banco': ['fondos'],
  'Extensión de tríceps en polea': ['extensionTriceps'],
  'Press francés con barra': ['pressFrances'],
  'Plancha frontal': ['plancha', null, 3.2],
  'Crunch abdominal': ['crunch', null, 2],
  'Elevación de piernas tumbado': ['elevacionPiernas', null, 2.8],
  'Giro ruso con kettlebell': ['giroRuso', null, 1.6],
  'Saltos de tijera': ['tijera', null, 0.9],
  'Escaladores (mountain climbers)': ['escaladores', null, 0.8],
  'Swing con kettlebell': ['swing', null, 1.6],
  'Burpees': ['burpee', null, 3.6, 'bucle'],
};

// ------------------------------------------------- calentamiento y estiramientos
const onda = (t) => Math.sin(2 * Math.PI * t);
const parado = (tronco = 180, vista = 'lado') => {
  if (vista === 'frente') { const f = cuerpo([100, 66], tronco, 'frente'); espejoPiernas(f, 4, 2); return f; }
  return dePie([100, 66], tronco);
};
const pared = (f, x) => linea(f, [x, 10], [x, SUELO]);
/** A cuatro apoyos: rodillas y manos en el suelo. */
function cuadrupedia() {
  const f = cuerpo([82, 92], 105);
  piernasAng(f, 0, -90);
  brazos(f, [f.hombros[0][0] + 2, SUELO], -1);
  return f;
}
/** Paso en el sitio: `alto` es el ángulo máximo del muslo. */
function pasos(t, alto, flexion) {
  const s = onda(t);
  const f = cuerpo([100, 66 - 3 * Math.abs(s)], 176);
  [s, -s].forEach((v, i) => {
    const sube = Math.max(v, 0);
    piernaAng(f, i, alto * sube, alto * sube - flexion * sube);
    brazoAng(f, i, -32 * v, -32 * v + 70);
  });
  return f;
}

Object.assign(MOVIMIENTOS, {
  trote: (t) => pasos(t, 35, 85),
  marcha: (t) => pasos(t, 88, 100),
  caminarRespirando(t) {
    const f = pasos(t, 24, 30);
    brazosAng(f, mezcla(10, 160, vaiven(t)), mezcla(14, 170, vaiven(t)));
    return f;
  },
  circulosBrazos(t) { const f = parado(); brazosAng(f, 360 * t, 360 * t); return f; },
  aperturas(t) { const f = parado(180, 'frente'); espejoBrazos(f, mezcla(92, 6, t), mezcla(94, -78, t)); return f; },
  flexionPared(t) {
    const h = [mezcla(114, 130, t), 0];
    h[1] = SUELO - Math.sqrt(Math.max(85 ** 2 - (h[0] - 96) ** 2, 0));
    const f = cuerpoRecto(h, [96, SUELO]);
    piernas(f, [98, SUELO], 1);
    brazos(f, [149, h[1] + 4], -1);
    pared(f, 151);
    return f;
  },
  pechoPuerta(t) {
    const f = dePie([mezcla(96, 108, t), 66], 180);
    brazo(f, 0, [84, 34], 1);
    brazoAng(f, 1, 5, 8);
    pared(f, 81);
    return f;
  },
  brazosAtras(t) { const f = parado(); const a = mezcla(-8, -62, t); brazosAng(f, a, a - 6); return f; },
  gatoVaca(t) {
    const f = cuadrupedia();
    const medio = mezclaPunto(f.pelvis, f.cuello, 0.5);
    f.espalda = [medio[0], medio[1] + mezcla(-11, 8, t)];
    f.cabeza = [f.cabeza[0], f.cabeza[1] + mezcla(10, -8, t)];
    return f;
  },
  remoAire(t) { const f = dePie([96, 66], 168); brazosAng(f, mezcla(86, -48, t), mezcla(90, 62, t)); return f; },
  posturaNino(t) {
    const f = cuerpo([mezcla(86, 78, t), mezcla(92, 102, t)], mezcla(130, 80, t));
    piernasAng(f, mezcla(22, 57, t), -90);
    const a = mezcla(40, 84, t);
    brazosAng(f, a, a);
    const medio = mezclaPunto(f.pelvis, f.cuello, 0.5);
    f.espalda = [medio[0], medio[1] - 11 * t]; // espalda redondeada al sentarse sobre los talones
    return f;
  },
  colgado(t) {
    const f = cuerpo([mezcla(97, 104, t), 80], mezcla(182, 178, t));
    linea(f, [64, 6], [136, 6]);
    brazos(f, [101, 8], -1);
    piernasAng(f, 18, -78);
    return f;
  },
  balanceo(t) {
    const f = parado();
    const a = mezcla(-38, 52, t);
    piernaAng(f, 0, a, a - 6);
    brazos(f, [132, 52], -1);
    pared(f, 135);
    return f;
  },
  cuadriceps(t) {
    const f = parado();
    piernaAng(f, 0, mezcla(0, -10, t), mezcla(0, -168, t));
    brazo(f, 0, pie(f), 1);
    brazoAng(f, 1, mezcla(10, 70, t), mezcla(10, 90, t));
    return f;
  },
  isquios(t) {
    const f = cuerpo([72, 112], mezcla(180, 126, t));
    piernasAng(f, 91, 91);
    brazos(f, [mezcla(98, 122, t), 108], -1);
    return f;
  },
  patadaBurro(t) {
    const f = cuadrupedia();
    piernaAng(f, 0, mezcla(0, -100, t), mezcla(-90, -172, t));
    return f;
  },
  figura4(t) {
    const f = cuerpo([86, 112], 90);
    piernaAng(f, 1, mezcla(-135, -168, t), mezcla(-35, -68, t));
    pierna(f, 0, mezclaPunto(f.caderas[1], f.piernas[1][0], 0.8), -1);
    brazos(f, f.piernas[1][0], -1);
    return f;
  },
  estocadaBaja(t) {
    const f = cuerpo([mezcla(88, 104, t), mezcla(90, 98, t)], 178);
    pierna(f, 0, [128, SUELO], 1);
    piernaAng(f, 1, -42, -92);
    brazos(f, f.piernas[0][0], -1);
    return f;
  },
  rotacionExterna(t) { const f = parado(180, 'frente'); espejoBrazos(f, 6, mezcla(-72, 104, t)); return f; },
  elevacionSinPeso(t) { const f = parado(180, 'frente'); const a = mezcla(10, 88, t); espejoBrazos(f, a, a + 4); return f; },
  brazoCruzado(t) {
    const f = parado(180, 'frente');
    brazoAng(f, 0, mezcla(10, -78, t), mezcla(10, -94, t));
    brazoAng(f, 1, mezcla(-10, 24, t), mezcla(-10, 128, t));
    return f;
  },
  cuelloLateral(t) {
    const f = parado(180, 'frente');
    f.cabeza = [f.cabeza[0] + mezcla(-8, 8, t), f.cabeza[1] + Math.abs(mezcla(-3, 3, t))];
    espejoBrazos(f, 10, 6);
    return f;
  },
  flexionCodos(t) { const f = parado(); brazosAng(f, 4, mezcla(6, 150, t)); return f; },
  munecas(t) {
    const f = parado();
    brazosAng(f, 24, 96);
    linea(f, mano(f), desde(mano(f), 8, 360 * t));
    return f;
  },
  bicepsPared(t) {
    const f = dePie([mezcla(96, 106, t), 66], 180);
    brazo(f, 0, [68, 52], 1);
    brazoAng(f, 1, 4, 8);
    pared(f, 65);
    return f;
  },
  extensionMuneca(t) {
    const f = parado();
    brazoAng(f, 0, 90, 90);
    const m = mano(f);
    const dedos = desde(m, 8, mezcla(80, 6, t));
    brazo(f, 1, dedos, -1);
    linea(f, m, dedos);
    return f;
  },
  extensionCodos(t) { const f = parado(); brazosAng(f, 140, mezcla(285, 142, t)); return f; },
  flexionRodillas(t) {
    const rodilla = [72, SUELO];
    const h = [126, SUELO - mezcla(36, 16, t)];
    const tronco = anguloEntre(rodilla, h);
    const f = cuerpo(desde(rodilla, LARGO.muslo, tronco), tronco);
    piernasAng(f, tronco - 180, -128);
    brazos(f, [130, SUELO], -1);
    return f;
  },
  tricepsArriba(t) {
    const f = parado();
    brazoAng(f, 0, 174, mezcla(240, 322, t));
    brazo(f, 1, f.brazos[0][0], -1);
    return f;
  },
  rotacionTorso(t) {
    const s = onda(t);
    const f = parado(180, 'frente');
    brazoAng(f, 0, 35 + 55 * s, 45 + 75 * s);
    brazoAng(f, 1, -35 + 55 * s, -45 + 75 * s);
    f.cabeza = [f.cabeza[0] + 4 * s, f.cabeza[1]];
    return f;
  },
  cobra(t) {
    const f = cuerpo([84, 114], mezcla(91, 138, t));
    piernasAng(f, -90, -90);
    brazos(f, [114, SUELO], -1);
    return f;
  },
  inclinacionLateral(t) {
    const f = parado(mezcla(180, 156, t), 'frente');
    brazoAng(f, 1, mezcla(225, 148, t), mezcla(165, 122, t));
    brazoAng(f, 0, 8, 6);
    return f;
  },
  tobillos(t) {
    const f = cuerpo([100, 66 - 7 * t], 180);
    piernas(f, [102, SUELO - 7 * t], 1);
    linea(f, pie(f), [111, SUELO]);
    brazosAng(f, 4, 6);
    return f;
  },
  gemelos(t) {
    const f = cuerpo([mezcla(94, 106, t), mezcla(72, 76, t)], 160);
    pierna(f, 0, [118, SUELO], 1);
    pierna(f, 1, [70, SUELO], 1);
    brazos(f, [148, 46], -1);
    pared(f, 151);
    return f;
  },
});

// Calentamiento y estiramientos (los que repiten un ejercicio del catálogo reutilizan su movimiento).
const DEMOS_CALENTAMIENTO = {
  'Trote suave en el sitio': ['trote', null, 0.8, 'bucle'],
  'Círculos de brazos': ['circulosBrazos', null, 2.4, 'bucle'],
  'Aperturas de brazos': ['aperturas', null, 2.2],
  'Flexiones lentas en pared': ['flexionPared', null, 4],
  'Estiramiento de pecho en puerta': ['pechoPuerta', null, 5],
  'Brazos entrelazados atrás': ['brazosAtras', null, 5],
  'Gato-vaca': ['gatoVaca', null, 4],
  'Remo con banda o sin carga': ['remoAire', null, 2.4],
  'Postura del niño': ['posturaNino', null, 6],
  'Colgarse de una barra o agarrar un poste': ['colgado', null, 5],
  'Sentadillas sin peso': ['sentadilla', null, 2.8],
  'Balanceo de piernas': ['balanceo', null, 1.8],
  'Cuádriceps de pie': ['cuadriceps', null, 5],
  'Isquiotibiales sentado': ['isquios', null, 5],
  'Patada de burro': ['patadaBurro', null, 2.4],
  'Figura 4 tumbado': ['figura4', null, 5],
  'Estocada baja con cadera adelante': ['estocadaBaja', null, 5],
  'Rotaciones externas con banda o sin carga': ['rotacionExterna', null, 2.4],
  'Elevaciones laterales sin peso': ['elevacionSinPeso', null, 2.4],
  'Brazo cruzado al pecho': ['brazoCruzado', null, 5],
  'Cuello lateral suave': ['cuelloLateral', null, 6],
  'Flexión de codos sin peso': ['flexionCodos', null, 2.4],
  'Rotación de muñecas': ['munecas', null, 1.4, 'bucle'],
  'Bíceps contra la pared': ['bicepsPared', null, 5],
  'Extensión de muñecas': ['extensionMuneca', null, 5],
  'Extensiones de codo sin peso': ['extensionCodos', null, 2.4],
  'Flexiones de rodillas lentas': ['flexionRodillas', null, 4],
  'Tríceps por encima de la cabeza': ['tricepsArriba', null, 5],
  'Rotaciones de torso': ['rotacionTorso', null, 2, 'bucle'],
  'Plancha corta': ['plancha', null, 3.2],
  'Cobra suave': ['cobra', null, 5],
  'Inclinación lateral de pie': ['inclinacionLateral', null, 5],
  'Marcha elevando rodillas': ['marcha', null, 1.2, 'bucle'],
  'Movilidad de tobillos': ['tobillos', null, 1.8],
  'Gemelos en la pared': ['gemelos', null, 5],
  'Respiración profunda caminando': ['caminarRespirando', null, 4, 'bucle'],
};
Object.assign(DEMOS, DEMOS_CALENTAMIENTO);

// -------------------------------------------------------------------- tiempo
const suavizar = (x) => x * x * (3 - 2 * x);
/** Ida y vuelta con pausas breves en los extremos. */
function vaiven(fase) {
  if (fase < 0.08) return 0;
  if (fase < 0.5) return suavizar((fase - 0.08) / 0.42);
  if (fase < 0.58) return 1;
  return suavizar(1 - (fase - 0.58) / 0.42);
}

// ------------------------------------------------------------------- dibujo
const segmento = (a, b, clase) => svg('line', { x1: a[0].toFixed(1), y1: a[1].toFixed(1), x2: b[0].toFixed(1), y2: b[1].toFixed(1), class: clase });
const articulacion = (p, clase = '') => svg('circle', { cx: p[0].toFixed(1), cy: p[1].toFixed(1), r: '2.4', class: `articulacion ${clase}`.trim() });

function dibujarProp(p) {
  const c = p.c;
  switch (p.tipo) {
    case 'mancuerna': {
      const g = svg('g', { class: `prop mancuerna${p.atras ? ' atras' : ''}` });
      g.append(segmento([c[0] - 6, c[1]], [c[0] + 6, c[1]], 'eje'),
        svg('rect', { x: (c[0] - 8).toFixed(1), y: (c[1] - 4).toFixed(1), width: '4', height: '8', rx: '1' }),
        svg('rect', { x: (c[0] + 4).toFixed(1), y: (c[1] - 4).toFixed(1), width: '4', height: '8', rx: '1' }));
      return g;
    }
    case 'disco': {
      const g = svg('g', { class: 'prop disco' });
      g.append(svg('circle', { cx: c[0].toFixed(1), cy: c[1].toFixed(1), r: String(p.r) }),
        svg('circle', { cx: c[0].toFixed(1), cy: c[1].toFixed(1), r: '2', class: 'centro' }));
      return g;
    }
    case 'kettlebell': {
      const g = svg('g', { class: 'prop kettlebell' });
      g.append(svg('circle', { cx: c[0].toFixed(1), cy: (c[1] + 7).toFixed(1), r: '6' }),
        svg('path', { d: `M${(c[0] - 4).toFixed(1)} ${(c[1] + 3).toFixed(1)} Q${c[0].toFixed(1)} ${(c[1] - 4).toFixed(1)} ${(c[0] + 4).toFixed(1)} ${(c[1] + 3).toFixed(1)}` }));
      return g;
    }
    case 'cable': {
      const g = svg('g', { class: 'prop cable' });
      g.append(segmento(p.a, p.b, ''), svg('circle', { cx: p.b[0].toFixed(1), cy: p.b[1].toFixed(1), r: '3.5', class: 'polea' }));
      return g;
    }
    case 'banda': return segmento(p.a, p.b, 'prop banda');
    case 'linea': return segmento(p.a, p.b, 'prop estructura');
    case 'caja': return svg('rect', { x: String(p.x), y: String(p.y), width: String(p.w), height: String(p.h), rx: '2', class: 'prop estructura' });
    default: return svg('g');
  }
}

function dibujarExtremidad(inicio, [medio, fin], clase) {
  return [segmento(inicio, medio, clase), segmento(medio, fin, clase), articulacion(medio, clase)];
}

function dibujarFigura(capa, f) {
  const lado = f.vista !== 'frente';
  const lejos = lado ? 'atras' : '';
  const nodos = [...f.props.filter((p) => p.tipo === 'caja' || p.tipo === 'linea').map(dibujarProp)];
  nodos.push(...dibujarExtremidad(f.caderas[1], f.piernas[1], `miembro ${lejos}`.trim()),
    ...dibujarExtremidad(f.hombros[1], f.brazos[1], `miembro ${lejos}`.trim()));
  // `espalda` (opcional) permite redondear o arquear el tronco.
  if (f.espalda) nodos.push(segmento(f.pelvis, f.espalda, 'tronco'), segmento(f.espalda, f.cuello, 'tronco'));
  else nodos.push(segmento(f.pelvis, f.cuello, 'tronco'));
  if (!lado) nodos.push(segmento(f.hombros[0], f.hombros[1], 'tronco fino'), segmento(f.caderas[0], f.caderas[1], 'tronco fino'));
  nodos.push(svg('circle', { cx: f.cabeza[0].toFixed(1), cy: f.cabeza[1].toFixed(1), r: String(LARGO.cabeza), class: 'cabeza' }));
  nodos.push(...dibujarExtremidad(f.caderas[0], f.piernas[0], 'miembro'),
    ...dibujarExtremidad(f.hombros[0], f.brazos[0], 'miembro'));
  nodos.push(...f.props.filter((p) => p.tipo !== 'caja' && p.tipo !== 'linea').map(dibujarProp));
  capa.replaceChildren(...nodos);
}

function escenario() {
  const raiz = svg('svg', { viewBox: '0 0 200 130', class: 'demo-svg', role: 'img' });
  const fondo = svg('g', { class: 'demo-rejilla', 'aria-hidden': 'true' });
  for (let x = 10; x < 200; x += 20) fondo.append(segmento([x, 6], [x, SUELO], ''));
  for (let y = 18; y < SUELO; y += 20) fondo.append(segmento([4, y], [196, y], ''));
  const suelo = segmento([4, SUELO + 1.5], [196, SUELO + 1.5], 'demo-suelo');
  const capa = svg('g', { class: 'demo-figura' });
  raiz.append(fondo, suelo, capa);
  return { raiz, capa };
}

// ---------------------------------------------------------------- reproductor
const demoActiva = { cuadro: null };

function detenerDemo() {
  cancelAnimationFrame(demoActiva.cuadro);
  demoActiva.cuadro = null;
}

/** Crea el reproductor de la demo de un ejercicio, o null si no tiene. */
function crearDemo(nombre, ayuda = 'Sigue el ritmo: baja controlando y sube con fuerza.') {
  const definicion = DEMOS[nombre];
  if (!definicion) return null;
  const [movimiento, variante = null, periodo = 2.4, modo = 'vaiven'] = definicion;
  const { raiz, capa } = escenario();
  raiz.setAttribute('aria-label', `Demostración animada: ${nombre}`);

  const quieto = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  const estadoDemo = { reproduciendo: !quieto, velocidad: 1, tiempo: 0, ultimo: null };
  const contador = el('span', { class: 'demo-contador' }, 'Rep 1');
  const pausa = el('button', { type: 'button', class: 'demo-boton', 'aria-label': 'Pausar' }, icono('pausa'));
  const lento = el('button', { type: 'button', class: 'demo-boton', 'aria-label': 'Cambiar velocidad' }, '1×');

  const pintar = () => {
    const fase = (estadoDemo.tiempo / periodo) % 1;
    const t = modo === 'bucle' ? fase : vaiven(fase);
    dibujarFigura(capa, MOVIMIENTOS[movimiento](t, variante));
    contador.textContent = `Rep ${Math.floor(estadoDemo.tiempo / periodo) + 1}`;
  };
  const paso = (ahora) => {
    const dialogo = raiz.closest('dialog');
    if (!raiz.isConnected || (dialogo && !dialogo.open)) return detenerDemo(); // ficha cerrada: no gastar CPU
    if (estadoDemo.ultimo !== null && estadoDemo.reproduciendo) {
      estadoDemo.tiempo += Math.min((ahora - estadoDemo.ultimo) / 1000, 0.1) * estadoDemo.velocidad;
    }
    estadoDemo.ultimo = ahora;
    pintar();
    demoActiva.cuadro = requestAnimationFrame(paso);
  };
  pausa.addEventListener('click', () => {
    estadoDemo.reproduciendo = !estadoDemo.reproduciendo;
    pausa.replaceChildren(icono(estadoDemo.reproduciendo ? 'pausa' : 'reproducir'));
    pausa.setAttribute('aria-label', estadoDemo.reproduciendo ? 'Pausar' : 'Reproducir');
  });
  lento.addEventListener('click', () => {
    estadoDemo.velocidad = estadoDemo.velocidad === 1 ? 0.5 : 1;
    lento.textContent = estadoDemo.velocidad === 1 ? '1×' : '0.5×';
  });
  if (quieto) { pausa.replaceChildren(icono('reproducir')); pausa.setAttribute('aria-label', 'Reproducir'); estadoDemo.tiempo = periodo * 0.5; }

  detenerDemo();
  pintar();
  demoActiva.cuadro = requestAnimationFrame(paso);
  return el('figure', { class: 'demo' },
    el('div', { class: 'demo-pantalla' }, raiz,
      el('span', { class: 'demo-etiqueta' }, el('i', { 'aria-hidden': 'true' }), 'Demo animada'), contador),
    el('figcaption', { class: 'demo-controles' }, pausa, lento,
      el('span', { class: 'demo-ayuda' }, ayuda)));
}
