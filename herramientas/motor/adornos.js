// La capa creativa: los adornos de una pieza.
//
// Un mueble que encaja y aguanta todavía puede ser fome. Un adorno es una forma que se CALA (atraviesa la pieza) o se GRABA
// (se dibuja en la cara de arriba, sin atravesarla): una flor en el respaldo, una fila de estrellas en el lateral, un
// corazón en la tapa. No es parte de ningún encaje, y por eso no es un «hueco»: a un hueco le llega la espiga de otra pieza
// (ui/motor/armable.js lo exige), a un adorno no le llega nada.
//
// En la receta un adorno son números (qué motivo, dónde, de qué tamaño), no un dibujo: `piezas[i].adornos`, con la lista
// blanca de bin/receta_formato.py (MOTIVOS, MODOS_ADORNO, ADORNO). Este motor los vuelve forma, y revisa lo que el formato
// no puede ver:
//
//   · que caiga dentro de la pieza y lejos del borde, de un hueco, de un encaje y de otro adorno;
//   · que nada quede suelto adentro de un calado (se cae al cortarlo);
//   · que la fresa pueda hacerlo: una fresa redonda no entra en una punta más fina que ella, y un calado chico sale
//     convertido en un hoyo sin forma. Se mide cuánto de la forma alcanza la fresa, no se supone.
//
// Que la pieza siga aguantando con el calado hecho lo revisa ui/motor/resiste.js, que le descuenta lo calado al tablero.
//
// Expone globalThis.TallaAdornos. En Node: require("ui/motor/geometria.js") primero.
(function () {
  "use strict";
  const G = globalThis.TallaGeo;
  const Ad = {};
  const TAU = Math.PI * 2;

  Ad.MODOS = ["calado", "grabado"];
  //: Los mismos rangos de bin/receta_formato.py (ADORNO). pruebas/test_app.py revisa que digan lo mismo.
  Ad.TAMANO = [6, 800];
  Ad.GIRO = [-360, 360];
  Ad.PROFUNDIDAD = [0.2, 5];
  //: Lo que baja un grabado si la receta no lo dice, en mm.
  Ad.GRABADO = 1.5;
  //: Cuánto material tiene que quedar entre un adorno y el borde, un hueco, un encaje u otro adorno, en mm. Con menos, el
  //: puente se quiebra al cortarlo o al primer golpe.
  Ad.MARGEN = 6;
  //: De la forma dibujada, cuánto tiene que alcanzar la fresa para que el calado se reconozca. Con menos, se rechaza.
  Ad.FIEL = 0.8;
  //: De lo ancho (o lo alto) de una pieza, cuánto pueden llevarse los calados en un mismo corte de lado a lado. Con más,
  //: la pieza queda hecha un marco y se quiebra al sacarla o al primer uso. Es una regla de taller, no un cálculo: que un
  //: tablero aguante el peso con su calado lo calcula ui/motor/resiste.js.
  Ad.TOPE = 0.6;

  /* ---------- Los componentes comprados ---------- */

  //: Lo que una pieza lleva y se compra hecho: un botón, un ventilador, un parlante. La receta dice cuál y dónde va su centro
  //: (`piezas[i].componentes`: {componente, x, y}); el recorte lo dibuja este motor, y desde ahí es un calado más: se revisa,
  //: se corta y se dibuja igual. Las mismas medidas de COMPONENTES en bin/receta_formato.py, que salieron de la hoja de
  //: datos del fabricante (AGENTS.md, «Componentes comprados»). `recorte`: el diámetro del agujero. `caras`: el recorte es
  //: un círculo cortado por cuatro lados rectos, a esa distancia entre lados opuestos. `tablero`: el tablero más grueso en
  //: que el componente se sujeta.
  Ad.COMPONENTES = {
    "boton-30": { recorte: 30, tablero: 5 },
    "boton-24": { recorte: 24, tablero: 5 },
    "ventilador-80": { recorte: 90, caras: 78.5 },
    "ventilador-120": { recorte: 126, caras: 117 },
    "parlante-visaton-fr10": { recorte: 100 },
    "parlante-visaton-frs8": { recorte: 73 },
  };
  //: Con cuántos lados se dibuja un recorte redondo. Las puntas del polígono van sobre el círculo: con 96 lados, el agujero
  //: de un botón de 30 mm queda a lo más 0,02 mm más angosto que su medida, y el fabricante da ±0,1.
  Ad.LADOS = 96;
  //: Lo que se le perdona a la separación de un recorte, en mm: sus puntos van redondeados a la milésima, y dos botones de
  //: 30 mm a 36 mm entre centros dejan justo los 6 mm que se piden.
  Ad.JUSTO = 0.01;
  //: Cada cuántos grados va un punto en el arco de un recorte de lados rectos.
  Ad.ARCO = 3;
  /** Los puntos del recorte de un componente con su centro en (x, y), antihorarios. [] si no se conoce. */
  Ad.recorte = function (id, x, y) {
    const c = Object.prototype.hasOwnProperty.call(Ad.COMPONENTES, id) ? Ad.COMPONENTES[id] : null;
    if (!c || !Number.isFinite(x) || !Number.isFinite(y)) return [];
    const R = c.recorte / 2, p = [];
    if (!c.caras) {
      for (let i = 0; i < Ad.LADOS; i++) { const t = (2 * Math.PI * i) / Ad.LADOS; p.push([x + R * Math.cos(t), y + R * Math.sin(t)]); }
      return p;
    }
    // Un círculo cortado por cuatro lados rectos: cada arco va de la punta de un lado a la punta del siguiente.
    const t0 = Math.acos(c.caras / 2 / R), abre = Math.PI / 2 - 2 * t0, n = Math.max(2, Math.ceil((abre * 180) / Math.PI / Ad.ARCO));
    for (let k = 0; k < 4; k++) {
      for (let i = 0; i <= n; i++) { const t = (k * Math.PI) / 2 + t0 + (abre * i) / n; p.push([x + R * Math.cos(t), y + R * Math.sin(t)]); }
    }
    return p;
  };
  const SIN = Object.freeze([]), juntos = new WeakMap();
  /**
   * Los adornos de una pieza y, después, el recorte de cada componente comprado, escrito como un adorno calado de forma
   * libre con su `componente`. Los adornos conservan su número. La misma lista mientras la pieza no cambie.
   */
  Ad.de = function (pieza) {
    const a = pieza && Array.isArray(pieza.adornos) ? pieza.adornos : SIN;
    const c = pieza && Array.isArray(pieza.componentes) ? pieza.componentes : SIN;
    if (!c.length) return a;
    const ya = juntos.get(c);
    if (ya && ya.a === a) return ya.todos;
    const todos = [...a];
    for (const x of c) {
      const pts = x && typeof x === "object" ? Ad.recorte(x.componente, x.x, x.y) : [];
      if (pts.length) todos.push({ motivo: "libre", modo: "calado", contorno: Ad.comandos(pts), componente: x.componente });
    }
    juntos.set(c, { a, todos });
    return todos;
  };

  /* ---------- Los motivos ---------- */
  // Cada uno devuelve su forma en un círculo de radio 1 con centro en el origen. `n`: [mínimo, máximo, de fábrica].

  const polar = (cuantos, r) => Array.from({ length: cuantos }, (_, i) => {
    const t = (i / cuantos) * TAU;
    const k = r(t);
    return [Math.cos(t) * k, Math.sin(t) * k];
  });
  /** Centra una forma en su caja y la lleva a radio 1. */
  function unidad(p) {
    const c = G.caja(p), cx = c.x + c.ancho / 2, cy = c.y + c.alto / 2;
    let r = 0;
    for (const q of p) r = Math.max(r, Math.hypot(q[0] - cx, q[1] - cy));
    return p.map((q) => [(q[0] - cx) / r, (q[1] - cy) / r]);
  }

  Ad.MOTIVOS = {
    flor: { n: [4, 10, 6], forma: (n) => polar(n * 24, (t) => 0.4 + 0.6 * Math.pow(Math.abs(Math.cos((n * t) / 2)), 0.75)) },
    estrella: { n: [4, 10, 5], forma: (n) => polar(n * 2, (t) => (Math.round((t / TAU) * n * 2) % 2 ? 0.45 : 1))
      .map((q) => [-q[1], q[0]]) },                                    // una punta hacia arriba
    sol: { n: [8, 16, 12], forma: (n) => polar(n * 12, (t) => 0.84 + 0.16 * Math.cos(n * t)) },
    circulo: { n: null, forma: () => polar(72, () => 1) },
    corazon: { n: null, forma: () => unidad(Array.from({ length: 96 }, (_, i) => {
      const t = (i / 96) * TAU;
      return [16 * Math.pow(Math.sin(t), 3), 13 * Math.cos(t) - 5 * Math.cos(2 * t) - 2 * Math.cos(3 * t) - Math.cos(4 * t)];
    })) },
    hoja: { n: null, forma: () => {
      const lado = (s) => Array.from({ length: 24 }, (_, i) => {
        const u = i / 24;
        return [s * 0.46 * Math.pow(Math.sin(Math.PI * u), 0.9), s * (2 * u - 1)];
      });
      return unidad([...lado(1), ...lado(-1)]);
    } },
    gota: { n: null, forma: () => unidad(Array.from({ length: 72 }, (_, i) => {
      const t = (i / 72) * TAU;
      return [Math.sin(t) * Math.pow(Math.sin(t / 2), 1.6), Math.cos(t)];
    })) },
    luna: { n: null, forma: () => {
      // Un disco al que se le saca otro, corrido hacia un lado: lo que queda es la luna.
      const d = 0.5, ro = 0.86, xi = (1 - ro * ro + d * d) / (2 * d), yi = Math.sqrt(1 - xi * xi);
      const a = Math.atan2(yi, xi), b = Math.atan2(yi, xi - d), p = [];
      for (let i = 0; i <= 44; i++) { const t = a + ((TAU - 2 * a) * i) / 44; p.push([Math.cos(t), Math.sin(t)]); }
      for (let i = 1; i < 32; i++) { const t = TAU - b - ((TAU - 2 * b) * i) / 32; p.push([d + ro * Math.cos(t), ro * Math.sin(t)]); }
      return unidad(p);
    } },
    rombo: { n: null, forma: () => [[0, 1], [-0.62, 0], [0, -1], [0.62, 0]] },
    hexagono: { n: null, forma: () => polar(6, () => 1) },
    //: Una forma propia: trae su contorno, ya en su lugar y a su tamaño.
    libre: { n: null, forma: null },
  };

  const entero = (x, a, b, f) => (Number.isInteger(x) && x >= a && x <= b ? x : f);
  const formas = new Map();
  /** La forma de un motivo en radio 1, antihoraria. Se calcula una vez. */
  Ad.forma = function (motivo, n) {
    const m = Ad.MOTIVOS[motivo];
    if (!m || !m.forma) return null;
    const k = m.n ? entero(n, m.n[0], m.n[1], m.n[2]) : 0;
    const clave = motivo + ":" + k;
    if (!formas.has(clave)) formas.set(clave, G.orientar(m.forma(k), true));
    return formas.get(clave);
  };

  const num = (x) => typeof x === "number" && Number.isFinite(x);
  const puntos = new WeakMap();
  /** Los puntos de un adorno en las coordenadas de su pieza, antihorarios. [] si no se entiende. Nunca lanza. */
  Ad.puntos = function (a) {
    if (!a || typeof a !== "object") return [];
    if (puntos.has(a)) return puntos.get(a);
    let p = [];
    try {
      if (a.motivo === "libre") p = G.orientar(G.leerContorno(a.contorno), true);
      else {
        const f = Ad.forma(a.motivo, a.n);
        if (f && num(a.x) && num(a.y) && num(a.tamano) && a.tamano > 0) {
          const r = a.tamano / 2, g = ((num(a.giro) ? a.giro : 0) * Math.PI) / 180, c = Math.cos(g), s = Math.sin(g);
          p = f.map((q) => [a.x + (q[0] * c - q[1] * s) * r, a.y + (q[0] * s + q[1] * c) * r]);
        }
      }
    } catch { p = []; }
    if (p.length < 3) p = [];
    puntos.set(a, p);
    return p;
  };
  const red = (x) => Math.round(x * 1000) / 1000;
  /** Los puntos vueltos comandos de contorno, como los de un hueco. */
  Ad.comandos = (p) => (p.length < 3 ? [] : [["M", red(p[0][0]), red(p[0][1])], ...p.slice(1).map((q) => ["L", red(q[0]), red(q[1])]), ["Z"]]);

  const contornos = new WeakMap();
  function deLaPieza(pieza) {
    const lista = Ad.de(pieza);
    if (!lista.length) return { calados: [], grabados: [] };
    if (contornos.has(lista)) return contornos.get(lista);
    const r = { calados: [], grabados: [] };
    for (const a of lista) {
      const p = Ad.puntos(a);
      if (!p.length) continue;
      if (a.modo === "calado") r.calados.push(Ad.comandos(p));
      else if (a.modo === "grabado") r.grabados.push({ contorno: Ad.comandos(p), profundidad: num(a.profundidad) ? a.profundidad : Ad.GRABADO });
    }
    contornos.set(lista, r);
    return r;
  }
  /** Los calados de una pieza, como contornos: atraviesan, así que para el dibujo y el 3D son huecos. */
  Ad.calados = (pieza) => deLaPieza(pieza).calados;
  /** Los grabados de una pieza: [{contorno, profundidad}]. */
  Ad.grabados = (pieza) => deLaPieza(pieza).grabados;

  /* ---------- ¿La fresa puede hacerlo? ---------- */

  const alSegmento = (q, a, b) => {
    const dx = b[0] - a[0], dy = b[1] - a[1], l2 = dx * dx + dy * dy;
    const t = l2 < 1e-18 ? 0 : Math.max(0, Math.min(1, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / l2));
    return Math.hypot(q[0] - a[0] - dx * t, q[1] - a[1] - dy * t);
  };
  /** De un punto al borde de un contorno cerrado (o a una ruta abierta, con `abierta`). */
  Ad.alBorde = function (q, p, abierta) {
    let d = Infinity;
    for (let i = abierta ? 1 : 0; i < p.length; i++) d = Math.min(d, alSegmento(q, p[(i + p.length - 1) % p.length], p[i]));
    return d;
  };

  /**
   * Qué le pasa a una forma calada con una fresa de `diametro` mm: {entra, sale, pierde}.
   *   · `entra`: si la fresa cabe en algún lado de la forma;
   *   · `sale`: de 0 a 1, qué parte del dibujo se lleva la fresa;
   *   · `pierde`: en mm, lo más lejos que queda un punto del dibujo de donde llega la fresa. Es lo que se acorta una punta.
   *
   * La fresa corta por dentro del dibujo. Su centro solo puede estar donde hay `radio` de aire para todos lados, así que lo
   * que de verdad sale es todo lo que queda a `radio` o menos de alguna de esas posiciones: una punta más fina que la fresa
   * sale redondeada y más corta, y una forma más angosta que la fresa no sale. Se mide sobre una grilla, con la distancia
   * de cada punto al borde: no depende de cómo esté dibujado el contorno ni se rompe con formas raras.
   */
  Ad.corte = function (p, diametro) {
    const nada = { entra: false, sale: 0, pierde: Infinity };
    if (!p || p.length < 3 || !(diametro > 0)) return nada;
    const r = diametro / 2, c = G.caja(p), mayor = Math.max(c.ancho, c.alto);
    if (!(mayor > 0)) return nada;
    // La grilla tiene que ver la fresa: celdas de menos de un radio, con tope para no eternizarse. Una fresa más fina que
    // la grilla más fina no le cambia nada a la forma que se alcance a medir: sale entera.
    const N = Math.max(40, Math.min(110, Math.ceil((mayor * 1.6) / r)));
    const paso = mayor / N;
    if (r < paso) return { entra: true, sale: 1, pierde: 0 };
    const nx = Math.max(1, Math.ceil(c.ancho / paso)), ny = Math.max(1, Math.ceil(c.alto / paso));
    // Por celda: 0 fuera de la forma, 1 dentro, 2 donde puede estar el centro de la fresa.
    const que = new Uint8Array(nx * ny);
    let dentro = 0, centros = 0;
    for (let j = 0; j < ny; j++) {
      for (let i = 0; i < nx; i++) {
        const q = [c.x + (i + 0.5) * paso, c.y + (j + 0.5) * paso];
        if (!G.dentro(q, p)) continue;
        dentro++;
        if (Ad.alBorde(q, p) >= r) { que[j * nx + i] = 2; centros++; } else que[j * nx + i] = 1;
      }
    }
    if (!dentro || !centros) return nada;
    // Un punto sale si tiene un centro posible a `radio` o menos. Tres cuartos de celda de holgura: es lo que mide la grilla.
    // Se busca el centro más cercano por anillos de celdas, de adentro hacia afuera, hasta que más lejos ya no puede mejorar.
    const holgura = paso * 0.75, tope = Math.max(nx, ny);
    let sale = centros, pierde = 0;
    for (let j = 0; j < ny; j++) {
      for (let i = 0; i < nx; i++) {
        if (que[j * nx + i] !== 1) continue;
        let mejor = Infinity;
        for (let k = 1; k <= tope && (k - 1) * paso < mejor; k++) {
          for (let b = j - k; b <= j + k; b++) {
            if (b < 0 || b >= ny) continue;
            const orilla = b === j - k || b === j + k;
            for (let a = i - k; a <= i + k; a += orilla ? 1 : 2 * k) {
              if (a < 0 || a >= nx || que[b * nx + a] !== 2) continue;
              const v = Math.hypot((a - i) * paso, (b - j) * paso);
              if (v < mejor) mejor = v;
            }
          }
        }
        const falta = mejor - r - holgura;
        if (falta <= 0) sale++; else pierde = Math.max(pierde, falta);
      }
    }
    return { entra: true, sale: sale / dentro, pierde };
  };
  //: De lo que mide el adorno, cuánto puede acortarle la fresa una punta sin que deje de reconocerse.
  Ad.PUNTA = 0.12;
  /** ¿Sale reconocible? La fresa se lleva casi todo el dibujo y no le acorta ninguna punta más de la cuenta. */
  Ad.fiel = function (p, diametro) {
    const k = Ad.corte(p, diametro), c = G.caja(p);
    return k.entra && k.sale >= Ad.FIEL && k.pierde <= Ad.PUNTA * Math.max(c.ancho, c.alto);
  };

  const finuras = new Map();
  /**
   * Qué tan gruesa puede ser la fresa frente a un motivo para que salga reconocible: diámetro de la fresa ÷ tamaño del adorno.
   *
   * Lo que alcanza la fresa depende solo de esa proporción, así que se busca una vez por motivo y vale para cualquier
   * tamaño, lugar y giro. Se parte de una fresa finísima y se engruesa de a poco hasta la primera que ya no lo deja
   * reconocible: así una medida que justo calza por casualidad en la grilla no se toma por buena.
   */
  Ad.finura = function (motivo, n) {
    const f = Ad.forma(motivo, n);
    if (!f) return 0;
    const m = Ad.MOTIVOS[motivo], clave = motivo + ":" + (m.n ? entero(n, m.n[0], m.n[1], m.n[2]) : 0);
    if (!finuras.has(clave)) {
      let razon = 0;
      for (let r = 0.012; r < 1; r *= 1.07) {
        if (!Ad.fiel(f, r * 2)) break;                    // la forma de radio 1 mide 2 de tamaño
        razon = r;
      }
      finuras.set(clave, razon);
    }
    return finuras.get(clave);
  };
  /** El tamaño más chico al que un motivo se puede calar con una fresa de `diametro` mm sin perder su forma, en mm enteros. */
  Ad.minimo = function (motivo, n, diametro) {
    const razon = Ad.finura(motivo, n);
    if (!(diametro > 0)) return Ad.TAMANO[0];
    return Math.max(Ad.TAMANO[0], Math.min(Ad.TAMANO[1], Math.ceil(razon > 0 ? diametro / razon : Ad.TAMANO[1])));
  };

  /* ---------- La revisión ---------- */

  const cruz = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
  /** ¿El contorno se cruza a sí mismo? Solo para las formas libres: las de los motivos no se cruzan por construcción. */
  function seCruza(p) {
    const n = p.length;
    for (let i = 0; i < n; i++) {
      const a = p[i], b = p[(i + 1) % n];
      for (let j = i + 2; j < n; j++) {
        if (i === 0 && j === n - 1) continue;                  // vecinos por la vuelta
        const c = p[j], d = p[(j + 1) % n];
        if (cruz(a, b, c) * cruz(a, b, d) < 0 && cruz(c, d, a) * cruz(c, d, b) < 0) return true;
      }
    }
    return false;
  }
  /** La menor distancia entre un contorno cerrado y una ruta abierta o un punto suelto. */
  function aLaRuta(p, ruta) {
    let d = Infinity;
    for (const q of ruta) d = Math.min(d, Ad.alBorde(q, p));
    for (const q of p) d = Math.min(d, ruta.length > 1 ? Ad.alBorde(q, ruta, true) : Math.hypot(q[0] - ruta[0][0], q[1] - ruta[0][1]));
    return d;
  }
  const diametroDe = (id) => { const m = /-(\d+(?:\.\d+)?)$/.exec(String(id || "")); return m ? Number(m[1]) : 0; };
  /** La fresa con que se cala una pieza: la de su contorno, que es la que la recorta. En mm; 0 si la pieza no lo dice. */
  Ad.fresaDe = function (pieza) {
    const ops = (pieza && pieza.operaciones) || [];
    const o = ops.find((x) => x && x.tipo === "contorno") || ops.find((x) => x && (x.tipo === "cajera" || x.tipo === "ranura"));
    return o ? diametroDe(o.fresa) : 0;
  };

  /**
   * De lo ancho y de lo alto de una pieza, la parte más grande que se llevan sus calados en un corte de lado a lado: de 0 a 1.
   * Se barre la pieza en los dos sentidos y en cada corte se suma lo calado.
   */
  Ad.quita = function (pieza) {
    const calados = Ad.de(pieza).filter((a) => a && a.modo === "calado")
      .map((a) => Ad.puntos(a)).filter((f) => f.length);
    if (!calados.length) return 0;
    const c = G.caja(G.leerContorno(pieza.contorno));
    let peor = 0;
    for (const eje of [0, 1]) {
      const otro = 1 - eje, desde = eje ? c.y : c.x, tramo = eje ? c.alto : c.ancho, total = eje ? c.ancho : c.alto;
      if (!(tramo > 0) || !(total > 0)) continue;
      for (let k = 0; k < 160; k++) {
        const s = desde + ((k + 0.5) / 160) * tramo;
        let ancho = 0;
        for (const v of calados) {
          const cortes = [];
          for (let i = 0; i < v.length; i++) {
            const a = v[i], b = v[(i + 1) % v.length];
            if ((a[eje] > s) !== (b[eje] > s)) cortes.push(a[otro] + ((s - a[eje]) / (b[eje] - a[eje])) * (b[otro] - a[otro]));
          }
          cortes.sort((x, y) => x - y);
          for (let i = 0; i + 1 < cortes.length; i += 2) ancho += cortes[i + 1] - cortes[i];
        }
        peor = Math.max(peor, ancho / total);
      }
    }
    return peor;
  };

  const malo = (frase, valores, gravedad) => ({ frase, valores: valores || {}, gravedad: gravedad || "bloquea" });
  const mm = (x) => Math.round(x * 10) / 10;

  /**
   * Lista de problemas de los adornos de una receta (vacía si se pueden hacer). Cada uno es {frase, valores, gravedad}, y
   * todos bloquean: un adorno mal puesto rompe la pieza o deja algo suelto bajo la fresa. Nunca lanza.
   * El recorte de un componente comprado se revisa igual que un calado, y se nombra con su número y su componente. Lo único
   * que avisa y no bloquea es un componente en un tablero más grueso que el que lo sujeta: el corte sale bien, y la persona
   * puede rebajar el tablero por detrás.
   * `solo`: el id de una pieza, para revisar solo esa.
   */
  Ad.revisar = function (receta, solo) {
    const e = [];
    try {
      if (!receta || !Array.isArray(receta.piezas)) return e;
      for (const p of receta.piezas) {
        const lista = p ? Ad.de(p) : SIN;
        if (!lista.length || (solo && p.id !== solo)) continue;
        const pieza = p.id;
        const nombre = (k) => (lista[k].componente ? `${k + 1} (${lista[k].componente})` : k + 1);
        // Lo que tiene que quedar alrededor: el margen de siempre, con la holgura de redondeo de un recorte.
        const margen = (x, y) => Ad.MARGEN - (x.componente || (y && y.componente) ? Ad.JUSTO : 0);
        const gruesos = new Set();
        // El material y el grueso de esta pieza: con varios materiales, no es siempre el de arriba de la receta.
        const md = G.materialDe(receta, p), grueso = md.grueso || 0;
        const borde = G.leerContorno(p.contorno);
        const huecos = (p.huecos || []).map((h) => G.leerContorno(h));
        const rutas = [];
        for (const o of p.operaciones || []) {
          if (o && Array.isArray(o.ruta) && o.ruta.length) rutas.push({ pts: o.ruta, r: diametroDe(o.fresa) / 2 });
          for (const q of (o && Array.isArray(o.puntos) ? o.puntos : [])) rutas.push({ pts: [q], r: diametroDe(o.fresa) / 2 });
        }
        const fresa = Ad.fresaDe(p) || 6;
        const formas = lista.map((a) => Ad.puntos(a));
        const quita = Ad.quita(p);
        if (quita > Ad.TOPE + 0.005) {
          e.push(malo("{pieza}: los calados se llevan el {pct}% de la pieza de lado a lado y queda un marco que se quiebra. Lo más que aguanta es {tope}%",
            { pieza, pct: Math.round(quita * 100), tope: Math.round(Ad.TOPE * 100) }));
        }
        for (let i = 0; i < lista.length; i++) {
          const a = lista[i], f = formas[i], n = nombre(i);
          const tablero = a.componente ? Ad.COMPONENTES[a.componente].tablero : 0;
          if (tablero && grueso > tablero + 0.01 && !gruesos.has(a.componente)) {
            gruesos.add(a.componente);
            e.push(malo("{pieza}: lleva {componente}, que se sujeta en un tablero de hasta {max} mm, y este mide {grueso}. Usa una placa más delgada, o rebaja el tablero por detrás, a mano, alrededor de cada uno",
              { pieza, componente: a.componente, max: tablero, grueso: mm(grueso) }, "aviso"));
          }
          if (!f.length || Math.abs(G.area(f)) < 1) { e.push(malo("{pieza}: el adorno {n} no encierra nada", { pieza, n })); continue; }
          if (a.motivo === "libre" && seCruza(f)) { e.push(malo("{pieza}: el dibujo del adorno {n} se cruza consigo mismo", { pieza, n })); continue; }
          // Dentro de la pieza, y con material hasta el borde.
          if (!f.every((q) => G.dentro(q, borde)) || G.separacion(f, borde) < 0.01) {
            e.push(malo("{pieza}: el adorno {n} se sale de la pieza", { pieza, n }));
            continue;
          }
          const alBorde = G.separacion(f, borde);
          if (alBorde < margen(a)) {
            e.push(malo("{pieza}: el adorno {n} queda a {hay} mm del borde y necesita {pide}: ahí la pieza se quiebra",
              { pieza, n, hay: mm(alBorde), pide: Ad.MARGEN }));
          }
          // Lejos de los huecos, que son encajes: ahí va a entrar otra pieza.
          for (const h of huecos) {
            if (G.separacion(f, h) < margen(a) || G.dentro(h[0], f) || G.dentro(f[0], h)) {
              e.push(malo("{pieza}: el adorno {n} toca un encaje: ahí va otra pieza", { pieza, n }));
              break;
            }
          }
          // Y de las cajas ciegas, ranuras y agujeros, que en el dibujo no se ven como huecos.
          for (const r of rutas) {
            if (r.pts.some((q) => G.dentro(q, f)) || aLaRuta(f, r.pts) < Ad.MARGEN + r.r) {
              e.push(malo("{pieza}: el adorno {n} toca un corte de la pieza (una ranura, una caja o un agujero)", { pieza, n }));
              break;
            }
          }
          // Entre adornos: un calado necesita material alrededor, y nada puede quedar suelto adentro.
          for (let j = 0; j < i; j++) {
            const o = lista[j], g = formas[j];
            if (!g.length) continue;
            const unoCala = a.modo === "calado" || o.modo === "calado";
            const adentro = G.dentro(f[0], g) || G.dentro(g[0], f);
            const aire = G.separacion(f, g);
            if (adentro && aire > 0.01 && unoCala) {
              const afuera = G.dentro(f[0], g) ? o : a;
              if (afuera.modo === "calado") e.push(malo("{pieza}: el adorno {a} queda adentro de un calado: se cae al cortarlo", { pieza, a: G.dentro(f[0], g) ? n : nombre(j) }));
              else if (aire < margen(a, o)) e.push(malo("{pieza}: los adornos {a} y {b} quedan muy juntos: dejan menos de {pide} mm de material", { pieza, a: nombre(j), b: n, pide: Ad.MARGEN }));
            } else if (aire < (unoCala ? margen(a, o) : 1)) {
              e.push(malo(aire < 0.01 ? "{pieza}: los adornos {a} y {b} se pisan"
                : "{pieza}: los adornos {a} y {b} quedan muy juntos: dejan menos de {pide} mm de material",
                { pieza, a: nombre(j), b: n, pide: unoCala ? Ad.MARGEN : 1 }));
            }
          }
          if (a.modo === "calado" && a.motivo !== "libre") {
            // Un motivo conocido se juzga por su proporción con la fresa: da lo mismo dónde esté y cómo esté girado.
            const pide = Ad.minimo(a.motivo, a.n, fresa);
            if (a.tamano < pide) {
              e.push(malo("{pieza}: el adorno {n} es muy fino para la fresa de {fresa} mm y sale sin forma. Calado, pide {pide} mm o más; grabado, sale bien",
                { pieza, n, fresa, pide }));
            }
          } else if (a.modo === "calado") {
            if (!Ad.corte(f, fresa).entra) {
              e.push(malo("{pieza}: la fresa de {fresa} mm no entra en el adorno {n}. Agrándalo, o grábalo en vez de calarlo", { pieza, n, fresa }));
            } else if (!Ad.fiel(f, fresa)) {
              e.push(malo("{pieza}: el adorno {n} es muy fino para la fresa de {fresa} mm y sale sin forma. Agrándalo, o grábalo en vez de calarlo",
                { pieza, n, fresa }));
            }
          } else {
            const baja = num(a.profundidad) ? a.profundidad : Ad.GRABADO;
            const F = globalThis.TallaFresas;
            if (F && md.tipo && !F.elegir(md.tipo, "grabado", { profundidad: baja })) {
              e.push(malo("{pieza}: no tengo una fresa para grabar el adorno {n} en ese material", { pieza, n }));
            }
            if (grueso && baja > grueso - 1) {
              e.push(malo("{pieza}: el grabado {n} baja {baja} mm y el material mide {grueso}: lo atraviesa", { pieza, n, baja: mm(baja), grueso: mm(grueso) }));
            }
          }
        }
      }
    } catch (ex) {
      e.push(malo("no pude revisar los adornos: {detalle}", { detalle: (ex && ex.message) || "error" }));
    }
    return e;
  };

  /* ---------- Lo que la máquina tiene que hacer ---------- */

  /**
   * Los cortes de los adornos de una pieza, con la misma forma de una operación de la receta más su recorrido cerrado:
   * [{tipo, fresa, profundidad, pasada, ruta, lado?, adorno: n}]. La receta no los guarda: salen de los adornos cada vez,
   * y la fresa la pone el motor (ui/motor/fresas.js), nunca la receta.
   *   · un calado es un contorno por dentro, con la misma fresa y la misma pasada que recortan la pieza;
   *   · un grabado sigue la línea del dibujo con la fresa de grabar de ese material, de una pasada.
   */
  Ad.operaciones = function (pieza, receta) {
    const ops = [];
    const lista = pieza ? Ad.de(pieza) : SIN;
    if (!lista.length) return ops;
    const F = globalThis.TallaFresas;
    const md = G.materialDe(receta, pieza), material = md.tipo, grueso = md.grueso || 0;
    const corta = (pieza.operaciones || []).find((x) => x && x.tipo === "contorno");
    lista.forEach((a, i) => {
      const p = Ad.puntos(a);
      if (!p.length) return;
      const ruta = [...p, p[0]].map((q) => [red(q[0]), red(q[1])]);
      if (a.modo === "calado") {
        const f = corta ? corta.fresa : (F && F.elegir(material, "contorno", { profundidad: grueso }) || {}).id;
        if (!f) return;
        ops.push({ tipo: "contorno", lado: "dentro", fresa: f, profundidad: (corta && corta.profundidad) || grueso,
          pasada: (corta && corta.pasada) || grueso, ruta, adorno: i + 1 });
      } else {
        const baja = num(a.profundidad) ? a.profundidad : Ad.GRABADO;
        const f = F && F.elegir(material, "grabado", { profundidad: baja });
        if (!f) return;
        ops.push({ tipo: "grabado", fresa: f.id, profundidad: baja, pasada: baja, ruta, adorno: i + 1 });
      }
    });
    return ops;
  };

  /* ---------- Poner varios de una vez ---------- */

  //: Cómo se reparten: uno al centro, una fila a lo largo, una rejilla, una corona alrededor del centro, o uno por esquina.
  Ad.ARREGLOS = ["uno", "fila", "rejilla", "corona", "esquinas"];

  const zonas = new WeakMap();
  /**
   * La zona libre de una pieza: el rectángulo más grande donde un adorno no toca nada, {x, y, ancho, alto}, o null si no hay.
   *
   * Una pieza no es su caja: tiene dedos en los cantos, lengüetas, huecos de encaje, ranuras y los adornos que ya lleva. Se cuadricula la caja, se
   * marca cada celda que queda dentro de la pieza y a más del margen de todo eso, y se busca el rectángulo más grande de
   * celdas marcadas. Es donde se reparten los adornos: así el primero que se pone ya cae en un lugar que sirve.
   */
  Ad.zona = function (pieza) {
    if (!pieza || !Array.isArray(pieza.contorno)) return null;
    if (zonas.has(pieza)) return zonas.get(pieza);
    let zona = null;
    try {
      const borde = G.leerContorno(pieza.contorno), c = G.caja(borde);
      const huecos = (pieza.huecos || []).map((h) => G.leerContorno(h));
      const rutas = [];
      for (const o of pieza.operaciones || []) {
        if (o && Array.isArray(o.ruta) && o.ruta.length) rutas.push({ pts: o.ruta, r: diametroDe(o.fresa) / 2 });
        for (const q of (o && Array.isArray(o.puntos) ? o.puntos : [])) rutas.push({ pts: [q], r: diametroDe(o.fresa) / 2 });
      }
      // Los adornos que la pieza ya lleva también ocupan lugar: el siguiente se reparte en lo que queda.
      const ya = Ad.de(pieza).map((a) => Ad.puntos(a)).filter((f) => f.length);
      const N = 64, paso = Math.max(c.ancho, c.alto) / N;
      const nx = Math.max(1, Math.floor(c.ancho / paso)), ny = Math.max(1, Math.floor(c.alto / paso));
      const aire = Ad.MARGEN + paso * 0.75;                 // la celda entera, no solo su centro, queda a más del margen
      const libre = (q) => {
        if (!G.dentro(q, borde) || Ad.alBorde(q, borde) < aire) return false;
        for (const h of huecos) if (G.dentro(q, h) || Ad.alBorde(q, h) < aire) return false;
        for (const f of ya) if (G.dentro(q, f) || Ad.alBorde(q, f) < aire) return false;
        for (const r of rutas) {
          const d = r.pts.length > 1 ? Ad.alBorde(q, r.pts, true) : Math.hypot(q[0] - r.pts[0][0], q[1] - r.pts[0][1]);
          if (d < aire + r.r) return false;
        }
        return true;
      };
      // El rectángulo más grande de celdas libres: por cada fila, cuántas libres seguidas hay hacia arriba en cada columna, y
      // sobre esas alturas el rectángulo mayor.
      const alto = new Array(nx).fill(0);
      let mejor = null;
      for (let j = 0; j < ny; j++) {
        for (let i = 0; i < nx; i++) alto[i] = libre([c.x + (i + 0.5) * paso, c.y + (j + 0.5) * paso]) ? alto[i] + 1 : 0;
        const pila = [];
        for (let i = 0; i <= nx; i++) {
          const h = i < nx ? alto[i] : 0;
          let desde = i;
          while (pila.length && pila[pila.length - 1][1] >= h) {
            const [d0, h0] = pila.pop();
            const area = h0 * (i - d0);
            if (area > 0 && (!mejor || area > mejor.area)) mejor = { area, i: d0, j: j - h0 + 1, w: i - d0, h: h0 };
            desde = d0;
          }
          pila.push([desde, h]);
        }
      }
      if (mejor) zona = { x: c.x + mejor.i * paso, y: c.y + mejor.j * paso, ancho: mejor.w * paso, alto: mejor.h * paso };
    } catch { zona = null; }
    zonas.set(pieza, zona);
    return zona;
  };

  /**
   * Los adornos de un arreglo sobre una pieza, listos para la receta. Se reparten en la zona libre de la pieza (Ad.zona).
   * Si no caben a ese tamaño o se topan entre ellos, lo dice Ad.revisar: aquí solo se ponen.
   * `o`: {motivo, modo, n, tamano, giro, arreglo, cuantos, filas, profundidad, corre}.
   */
  Ad.repartir = function (pieza, o) {
    const m = Ad.MOTIVOS[o && o.motivo];
    const c = m && m.forma ? Ad.zona(pieza) : null;
    if (!c) return [];
    const t = Math.max(Ad.TAMANO[0], Math.min(Ad.TAMANO[1], Number(o.tamano) || 40));
    const cx = c.x + c.ancho / 2, cy = c.y + c.alto / 2;
    const largo = c.ancho >= c.alto;
    const cuantos = Math.max(1, Math.min(24, Math.round(Number(o.cuantos) || 3)));
    const filas = Math.max(1, Math.min(8, Math.round(Number(o.filas) || 2)));
    const giro = Number(o.giro) || 0;
    const base = { motivo: o.motivo, modo: o.modo === "grabado" ? "grabado" : "calado" };
    if (m.n) base.n = entero(Math.round(Number(o.n)), m.n[0], m.n[1], m.n[2]);
    if (base.modo === "grabado" && num(o.profundidad)) base.profundidad = o.profundidad;
    const uno = (x, y, g) => {
      const a = { ...base, x: red(x), y: red(y), tamano: red(t) };
      if (g) a.giro = red(((g % 360) + 360) % 360);
      return a;
    };
    // A lo largo de un tramo, `k` centros repartidos parejo, con el primero y el último pegados a los bordes de la zona.
    const reparte = (desde, tramo, k) => {
      const util = Math.max(0, tramo - t);
      return Array.from({ length: k }, (_, i) => desde + t / 2 + (k === 1 ? util / 2 : (util * i) / (k - 1)));
    };
    let puestos;
    switch (o.arreglo) {
      case "fila": {
        const xs = reparte(largo ? c.x : c.y, largo ? c.ancho : c.alto, cuantos);
        puestos = xs.map((v) => (largo ? uno(v, cy, giro) : uno(cx, v, giro)));
        break;
      }
      case "rejilla": {
        const xs = reparte(c.x, c.ancho, largo ? cuantos : filas), ys = reparte(c.y, c.alto, largo ? filas : cuantos);
        puestos = ys.flatMap((y) => xs.map((x) => uno(x, y, giro)));
        break;
      }
      case "corona": {
        const r = Math.max(0, Math.min(c.ancho, c.alto) / 2 - t / 2);
        puestos = Array.from({ length: cuantos }, (_, i) => {
          const a = (i / cuantos) * TAU + Math.PI / 2;
          return uno(cx + Math.cos(a) * r, cy + Math.sin(a) * r, giro + (a * 180) / Math.PI - 90);
        });
        break;
      }
      case "esquinas": {
        const d = t / 2;
        puestos = [[c.x + d, c.y + d], [c.x + c.ancho - d, c.y + d], [c.x + c.ancho - d, c.y + c.alto - d], [c.x + d, c.y + c.alto - d]]
          .map((q) => uno(q[0], q[1], giro));
        break;
      }
      default: puestos = [uno(cx, cy, giro)];
    }
    // `corre`: [a lo ancho, a lo alto], de -1 a 1. Mueve el grupo entero dentro de la zona libre, hasta tocar su borde.
    const corre = Array.isArray(o.corre) ? o.corre.map((v) => Math.max(-1, Math.min(1, Number(v) || 0))) : [0, 0];
    if (corre[0] || corre[1]) {
      const xs = puestos.map((a) => a.x), ys = puestos.map((a) => a.y);
      const holgura = (min, max, desde, tramo, k) => (k < 0 ? min - t / 2 - desde : desde + tramo - (max + t / 2)) * k;
      const dx = holgura(Math.min(...xs), Math.max(...xs), c.x, c.ancho, corre[0]);
      const dy = holgura(Math.min(...ys), Math.max(...ys), c.y, c.alto, corre[1]);
      puestos = puestos.map((a) => ({ ...a, x: red(a.x + Math.max(0, Math.abs(dx)) * Math.sign(corre[0])), y: red(a.y + Math.max(0, Math.abs(dy)) * Math.sign(corre[1])) }));
    }
    return puestos;
  };

  /**
   * El tamaño más grande al que ese arreglo entra en la zona libre de la pieza, en mm enteros (0 si no entra ninguno).
   * Deja el margen entre un adorno y el de al lado y, si es calado, respeta el tope de lo que se le puede sacar a la pieza
   * de lado a lado. Sirve para que la interfaz no ofrezca un tamaño que se va a rechazar.
   */
  Ad.maximo = function (pieza, o) {
    const c = Ad.zona(pieza);
    if (!c) return 0;
    const caja = G.caja(G.leerContorno(pieza.contorno));
    const aLoLargo = c.ancho >= c.alto;                                  // hacia dónde corre una fila
    const largo = Math.max(c.ancho, c.alto), corto = Math.min(c.ancho, c.alto), m = Ad.MARGEN;
    // Lo que mide la pieza entera en el sentido largo y en el corto de la zona: sobre eso se cuenta el tope de un calado.
    const tope = o && o.modo === "grabado" ? Infinity : Ad.TOPE;
    const pL = (aLoLargo ? caja.ancho : caja.alto) * tope, pC = (aLoLargo ? caja.alto : caja.ancho) * tope;
    const cuantos = Math.max(1, Math.min(24, Math.round(Number(o && o.cuantos) || 3)));
    const filas = Math.max(1, Math.min(8, Math.round(Number(o && o.filas) || 2)));
    const cabenEn = (tramo, k) => (tramo - m * (k - 1)) / k;
    let t;
    switch (o && o.arreglo) {
      case "fila": t = Math.min(corto, cabenEn(largo, cuantos), pC, pL / cuantos); break;
      case "rejilla": t = Math.min(cabenEn(largo, cuantos), cabenEn(corto, filas), pL / cuantos, pC / filas); break;
      case "esquinas": t = Math.min(cabenEn(largo, 2), cabenEn(corto, 2), pL / 2, pC / 2); break;
      // En la corona los centros van en un círculo de radio R = corto/2 − t/2, y entre vecinos hay 2·R·sen(π/k). Un corte de
      // lado a lado cruza a lo más tres: los dos de los costados y uno que asoma.
      case "corona": {
        const k = Math.max(2, cuantos), s = Math.sin(Math.PI / k);
        t = Math.min(corto / 2, (corto * s - m) / (1 + s), Math.min(pL, pC) / Math.min(3, k));
        break;
      }
      default: t = Math.min(corto, pL, pC);
    }
    return Math.max(0, Math.min(Ad.TAMANO[1], Math.floor(t)));
  };

  /** La receta con otros adornos en una pieza (sin tocar la original). Con una lista vacía, la pieza queda sin el campo. */
  Ad.poner = function (receta, idPieza, adornos) {
    return { ...receta, piezas: receta.piezas.map((p) => {
      if (p.id !== idPieza) return p;
      const q = { ...p };
      if (adornos && adornos.length) q.adornos = adornos; else delete q.adornos;
      return q;
    }) };
  };

  globalThis.TallaAdornos = Ad;
  if (typeof module !== "undefined" && module.exports) module.exports = Ad;
})();
