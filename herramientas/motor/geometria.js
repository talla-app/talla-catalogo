// Geometría de Talla: contornos en MILÍMETROS, offsets, triangulación con huecos y extrusión.
//
// Nace de pieza/docs/portada3d.js (leerContorno, normales, desplazar, sinLazos, triangular, extruir), con tres diferencias que
// importan: aquí las unidades son milímetros de verdad (portada3d normalizaba a 0–1, y las tolerancias venían de ahí), los
// contornos aceptan arcos elípticos y bézier además de M/L/A/Z, y la triangulación soporta HUECOS, que es lo que hace falta para
// una pieza con agujeros.
//
// Lo de aquí es la vista previa: aproximada y al instante. El código G lo arma el host, exacto, y pruebas/contrato_app.py revisa
// que los dos digan lo mismo. Nada de este archivo decide un corte.
(function () {
  "use strict";

  const G = {};
  const TAU = Math.PI * 2;

  // Tolerancias en mm. CUERDA es cuánto se permite que una curva discretizada se separe de la curva real.
  G.CUERDA = 0.05;
  G.JUNTA = 1e-4;        // dos puntos más cerca que esto son el mismo punto
  const EPS = 1e-9;

  /* ---------- Básicos ---------- */

  // Área con signo (shoelace): positiva si el contorno va en sentido antihorario.
  G.area = function (p) {
    let a = 0;
    for (let i = 0, n = p.length; i < n; i++) {
      const q = p[i], r = p[(i + 1) % n];
      a += q[0] * r[1] - r[0] * q[1];
    }
    return a / 2;
  };

  G.perimetro = function (p) {
    let l = 0;
    for (let i = 0, n = p.length; i < n; i++) {
      const q = p[i], r = p[(i + 1) % n];
      l += Math.hypot(r[0] - q[0], r[1] - q[1]);
    }
    return l;
  };

  G.caja = function (p) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const q of p) {
      if (q[0] < x0) x0 = q[0];
      if (q[1] < y0) y0 = q[1];
      if (q[0] > x1) x1 = q[0];
      if (q[1] > y1) y1 = q[1];
    }
    return { x: x0, y: y0, ancho: x1 - x0, alto: y1 - y0 };
  };

  // Deja el contorno en el sentido pedido (true = antihorario) sin copiarlo si ya está.
  G.orientar = function (p, antihorario) {
    return G.area(p) < 0 === !!antihorario ? p.slice().reverse() : p;
  };

  // ¿El punto está dentro del contorno? Cruces de rayo, con los bordes contados de forma consistente.
  G.dentro = function (q, p) {
    let d = false;
    for (let i = 0, j = p.length - 1; i < p.length; j = i++) {
      const a = p[i], b = p[j];
      if (a[1] > q[1] !== b[1] > q[1] && q[0] < ((b[0] - a[0]) * (q[1] - a[1])) / (b[1] - a[1]) + a[0]) d = !d;
    }
    return d;
  };

  /* ---------- Leer un contorno de la receta ---------- */

  // Cuántos tramos para que una curva de este radio no se separe más de `cuerda` de la real.
  function tramos(radio, barrido, cuerda) {
    if (!(radio > 0)) return 1;
    const c = Math.min(cuerda, radio * 0.999);
    const paso = 2 * Math.acos(1 - c / radio);
    return Math.max(1, Math.min(720, Math.ceil(Math.abs(barrido) / paso)));
  }

  // Arco elíptico de SVG, de (x0,y0) a (x,y). Parametrización por centro, según la especificación (F.6.5), así que acepta
  // elipses y rotación, no solo círculos.
  function arco(pts, x0, y0, rx, ry, giro, grande, sentido, x, y, cuerda) {
    rx = Math.abs(rx);
    ry = Math.abs(ry);
    if (rx < EPS || ry < EPS || (Math.abs(x - x0) < EPS && Math.abs(y - y0) < EPS)) {
      pts.push([x, y]);
      return;
    }
    const f = (giro * Math.PI) / 180, cf = Math.cos(f), sf = Math.sin(f);
    const dx = (x0 - x) / 2, dy = (y0 - y) / 2;
    const x1 = cf * dx + sf * dy, y1 = -sf * dx + cf * dy;
    const lam = (x1 * x1) / (rx * rx) + (y1 * y1) / (ry * ry);
    if (lam > 1) {
      const s = Math.sqrt(lam);
      rx *= s;
      ry *= s;
    }
    const num = rx * rx * ry * ry - rx * rx * y1 * y1 - ry * ry * x1 * x1;
    const den = rx * rx * y1 * y1 + ry * ry * x1 * x1;
    let k = den > EPS ? Math.sqrt(Math.max(0, num / den)) : 0;
    if (!!grande === !!sentido) k = -k;
    const cx1 = (k * rx * y1) / ry, cy1 = (-k * ry * x1) / rx;
    const cx = cf * cx1 - sf * cy1 + (x0 + x) / 2, cy = sf * cx1 + cf * cy1 + (y0 + y) / 2;

    const ux = (x1 - cx1) / rx, uy = (y1 - cy1) / ry;
    const vx = (-x1 - cx1) / rx, vy = (-y1 - cy1) / ry;
    const t0 = Math.atan2(uy, ux);
    let dt = Math.atan2(ux * vy - uy * vx, ux * vx + uy * vy);
    if (!sentido && dt > 0) dt -= TAU;
    if (sentido && dt < 0) dt += TAU;

    const n = tramos(Math.max(rx, ry), dt, cuerda);
    for (let s = 1; s <= n; s++) {
      const t = t0 + (dt * s) / n, ct = Math.cos(t), st = Math.sin(t);
      pts.push([cx + rx * cf * ct - ry * sf * st, cy + rx * sf * ct + ry * cf * st]);
    }
  }

  // Bézier cúbica y cuadrática: los tramos salen del largo del polígono de control, que siempre es mayor o igual que la curva.
  function bezier(pts, p0, c1, c2, p3, cuerda) {
    const l = Math.hypot(c1[0] - p0[0], c1[1] - p0[1]) + Math.hypot(c2[0] - c1[0], c2[1] - c1[1])
            + Math.hypot(p3[0] - c2[0], p3[1] - c2[1]);
    const n = Math.max(1, Math.min(720, Math.ceil(l / Math.max(cuerda * 6, 1e-3))));
    for (let s = 1; s <= n; s++) {
      const t = s / n, u = 1 - t;
      const a = u * u * u, b = 3 * u * u * t, c = 3 * u * t * t, d = t * t * t;
      pts.push([a * p0[0] + b * c1[0] + c * c2[0] + d * p3[0], a * p0[1] + b * c1[1] + c * c2[1] + d * p3[1]]);
    }
  }

  /**
   * Convierte el contorno de una receta en puntos, en milímetros.
   * @param {Array} cmds comandos [["M",x,y],["L",x,y],["C",…],["Q",…],["A",rx,ry,giro,grande,sentido,x,y],["Z"]]
   * @param {Object} [opc] {cuerda, antihorario}
   * @returns {Array<[number,number]>} sin repetir el punto de cierre
   */
  G.leerContorno = function (cmds, opc) {
    const o = opc || {}, cuerda = o.cuerda || G.CUERDA;
    if (!Array.isArray(cmds) || !cmds.length) return [];
    const pts = [];
    let x = 0, y = 0;
    for (const cm of cmds) {
      if (!Array.isArray(cm) || !cm.length) continue;
      const c = cm[0];
      if (c === "M" || c === "L") {
        x = cm[1];
        y = cm[2];
        pts.push([x, y]);
      } else if (c === "C") {
        bezier(pts, [x, y], [cm[1], cm[2]], [cm[3], cm[4]], [cm[5], cm[6]], cuerda);
        x = cm[5];
        y = cm[6];
      } else if (c === "Q") {
        // Una cuadrática es una cúbica con los dos controles a dos tercios del punto de control.
        const c1 = [x + (2 / 3) * (cm[1] - x), y + (2 / 3) * (cm[2] - y)];
        const c2 = [cm[3] + (2 / 3) * (cm[1] - cm[3]), cm[4] + (2 / 3) * (cm[2] - cm[4])];
        bezier(pts, [x, y], c1, c2, [cm[3], cm[4]], cuerda);
        x = cm[3];
        y = cm[4];
      } else if (c === "A") {
        arco(pts, x, y, cm[1], cm[2], cm[3], cm[4], cm[5], cm[6], cm[7], cuerda);
        x = cm[6];
        y = cm[7];
      }
      // Z no agrega punto: el contorno se guarda sin repetir el primero.
    }
    // Fuera el punto final si repite el primero, y fuera los puntos pegados.
    const p = [];
    for (const q of pts) {
      const u = p[p.length - 1];
      if (!u || Math.hypot(q[0] - u[0], q[1] - u[1]) > G.JUNTA) p.push(q);
    }
    while (p.length > 1 && Math.hypot(p[p.length - 1][0] - p[0][0], p[p.length - 1][1] - p[0][1]) <= G.JUNTA) p.pop();
    return o.antihorario === false ? p : G.orientar(p, true);
  };

  /* ---------- Offsets ---------- */

  // Normal promediada por vértice, con el factor de la esquina: en un pico, la normal se alarga para que el borde desplazado
  // mantenga la distancia. Acotado para que una esquina muy aguda no se vaya al infinito.
  G.normales = function (p) {
    const N = p.length, n = [];
    for (let i = 0; i < N; i++) {
      const a = p[(i - 1 + N) % N], b = p[i], c = p[(i + 1) % N];
      let x1 = b[1] - a[1], y1 = -(b[0] - a[0]);
      const l1 = Math.hypot(x1, y1) || 1;
      x1 /= l1;
      y1 /= l1;
      let x2 = c[1] - b[1], y2 = -(c[0] - b[0]);
      const l2 = Math.hypot(x2, y2) || 1;
      x2 /= l2;
      y2 /= l2;
      let x = x1 + x2, y = y1 + y2;
      const l = Math.hypot(x, y) || 1;
      x /= l;
      y /= l;
      n.push([x, y, 1 / Math.max(0.55, x * x1 + y * y1)]);
    }
    return n;
  };

  // Al meter un contorno hacia adentro se forman lazos chicos en las curvas cerradas: cada lazo se junta en su punto de cruce.
  // Se conserva la cantidad de índices, para que los anillos de la extrusión sigan calzando.
  G.sinLazos = function (p) {
    const N = p.length;
    const cr = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
    for (let vuelta = 0; vuelta < 40; vuelta++) {
      let hubo = false;
      for (let i = 0; i < N && !hubo; i++) {
        const a = p[i], b = p[(i + 1) % N];
        for (let k = 2; k < N / 2 && !hubo; k++) {
          const j = (i + k) % N, c = p[j], d = p[(j + 1) % N];
          const d1 = cr(a, b, c), d2 = cr(a, b, d), d3 = cr(c, d, a), d4 = cr(c, d, b);
          if (d1 * d2 < 0 && d3 * d4 < 0) {
            const t = d3 / (d3 - d4), x = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
            for (let m = 1; m <= k; m++) p[(i + m) % N] = x;
            hubo = true;
          }
        }
      }
      if (!hubo) break;
    }
    return p;
  };

  /**
   * Desplaza un contorno `d` milímetros: positivo hacia afuera, negativo hacia adentro.
   * Es la vista previa de la compensación del radio de la fresa, no el corte: el offset exacto lo hace el host.
   */
  G.desplazar = function (p, d, n) {
    const nn = n || G.normales(p);
    return G.sinLazos(p.map((q, i) => [q[0] + nn[i][0] * d * nn[i][2], q[1] + nn[i][1] * d * nn[i][2]]));
  };

  // Quita puntos que no aportan forma: guarda uno cuando la curva ya giró lo suficiente o el tramo se hizo largo.
  G.simplificar = function (p, giroMax, largoMax) {
    if (p.length < 4) return p.slice();
    const gm = giroMax || 0.09, lm = largoMax || 8;
    const res = [p[0]];
    let acum = 0, largo = 0;
    for (let i = 1; i < p.length; i++) {
      const a = p[i - 1], b = p[i], c = p[(i + 1) % p.length];
      const t1 = Math.atan2(b[1] - a[1], b[0] - a[0]), t2 = Math.atan2(c[1] - b[1], c[0] - b[0]);
      let g = t2 - t1;
      if (g > Math.PI) g -= TAU;
      if (g < -Math.PI) g += TAU;
      acum += g;
      largo += Math.hypot(b[0] - a[0], b[1] - a[1]);
      if (Math.abs(acum) > gm || largo > lm) {
        res.push(b);
        acum = 0;
        largo = 0;
      }
    }
    return res;
  };

  /* ---------- Triangulación, con huecos ---------- */

  const cruz = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);

  /** De un punto a un segmento, en mm. */
  function alSegmento(q, a, b) {
    const dx = b[0] - a[0], dy = b[1] - a[1], l2 = dx * dx + dy * dy;
    const t = l2 < 1e-18 ? 0 : Math.max(0, Math.min(1, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / l2));
    return Math.hypot(q[0] - a[0] - dx * t, q[1] - a[1] - dy * t);
  }
  /** Dos segmentos que se cruzan de lado a lado. El toque en una punta lo ve la distancia, que da cero. */
  function seCruzan(a, b, c, d) {
    const d1 = cruz(a, b, c), d2 = cruz(a, b, d), d3 = cruz(c, d, a), d4 = cruz(c, d, b);
    return ((d1 > EPS && d2 < -EPS) || (d1 < -EPS && d2 > EPS)) && ((d3 > EPS && d4 < -EPS) || (d3 < -EPS && d4 > EPS));
  }
  /** La separación midiendo cada tramo de `a` contra cada tramo de `b`. Es la cuenta de referencia (ver G.separacion). */
  function separacionTodos(a, b) {
    let menor = Infinity;
    for (let i = 0; i < a.length; i++) {
      const a0 = a[i], a1 = a[(i + 1) % a.length];
      for (let j = 0; j < b.length; j++) {
        const b0 = b[j], b1 = b[(j + 1) % b.length];
        if (seCruzan(a0, a1, b0, b1)) return 0;
        const d = Math.min(alSegmento(a0, b0, b1), alSegmento(b0, a0, a1));
        if (d < menor) menor = d;
      }
    }
    return menor;
  }
  G._separacionTodos = separacionTodos;   // para las pruebas: la rápida tiene que dar lo mismo

  // Un índice de tramos. Un aro curvo trae casi 3.000 puntos y su ojo otros tantos: medir cada tramo contra cada tramo son
  // millones de pares, y una lámpara demoraba segundos en dibujarse y en revisarse. El índice es un árbol de cajas sobre los
  // tramos de un contorno cerrado, en su orden (los tramos seguidos están cerca). Una pregunta deja fuera solo las cajas que
  // no pueden cambiar la respuesta, y lo que queda se mide con la misma cuenta de siempre: la respuesta es la misma, número
  // por número.
  const HOJA = 8;               // cuántos tramos van juntos en la última caja
  const MUCHOS = 4096;          // pares de tramos desde donde conviene el índice
  function arbol(p) {
    const n = p.length;
    const arma = (i0, i1) => {
      const c = { i0, i1, x0: Infinity, y0: Infinity, x1: -Infinity, y1: -Infinity, h: null };
      if (i1 - i0 <= HOJA) {
        for (let k = i0; k < i1; k++) {
          const a = p[k], b = p[(k + 1) % n];
          c.x0 = Math.min(c.x0, a[0], b[0]); c.y0 = Math.min(c.y0, a[1], b[1]);
          c.x1 = Math.max(c.x1, a[0], b[0]); c.y1 = Math.max(c.y1, a[1], b[1]);
        }
      } else {
        const m = (i0 + i1) >> 1, u = arma(i0, m), v = arma(m, i1);
        c.h = [u, v];
        c.x0 = Math.min(u.x0, v.x0); c.y0 = Math.min(u.y0, v.y0); c.x1 = Math.max(u.x1, v.x1); c.y1 = Math.max(u.y1, v.y1);
      }
      return c;
    };
    return n ? arma(0, n) : null;
  }
  /** Lo más cerca de q que puede estar un tramo de la caja c. */
  function aCaja(c, q) {
    const dx = Math.max(c.x0 - q[0], 0, q[0] - c.x1), dy = Math.max(c.y0 - q[1], 0, q[1] - c.y1);
    return Math.sqrt(dx * dx + dy * dy);
  }
  /**
   * La distancia de q al tramo más cercano de p, o `m` si ninguno está más cerca. Una caja más lejos que `m` (y una
   * milmillonésima de mm, por el redondeo) no tiene ningún tramo que baje `m`.
   */
  function masCerca(t, p, q, m) {
    const n = p.length, pila = [t];
    while (pila.length) {
      const c = pila.pop();
      if (aCaja(c, q) > m + 1e-9) continue;
      if (c.h) { if (aCaja(c.h[0], q) <= aCaja(c.h[1], q)) pila.push(c.h[1], c.h[0]); else pila.push(c.h[0], c.h[1]); continue; }
      for (let k = c.i0; k < c.i1; k++) { const d = alSegmento(q, p[k], p[(k + 1) % n]); if (d < m) m = d; }
    }
    return m;
  }
  /**
   * ¿El tramo a0→a1 cruza algún tramo de p (con la cuenta de seCruzan)? Dos tramos que se cruzan comparten un punto, así
   * que sus cajas se tocan: una caja que queda a más de una millonésima de mm del tramo no tiene ninguno que lo cruce.
   */
  function cruzaAlguno(t, p, a0, a1) {
    const n = p.length, M = 1e-6;
    const x0 = Math.min(a0[0], a1[0]) - M, x1 = Math.max(a0[0], a1[0]) + M, y0 = Math.min(a0[1], a1[1]) - M, y1 = Math.max(a0[1], a1[1]) + M;
    const pila = [t];
    while (pila.length) {
      const c = pila.pop();
      if (c.x0 > x1 || c.x1 < x0 || c.y0 > y1 || c.y1 < y0) continue;
      if (c.h) { pila.push(c.h[0], c.h[1]); continue; }
      for (let k = c.i0; k < c.i1; k++) if (seCruzan(a0, a1, p[k], p[(k + 1) % n])) return true;
    }
    return false;
  }
  /**
   * G.dentro(q, p) con el índice de p: cuenta los mismos cruces del rayo, con la misma cuenta y cada tramo dado vuelta igual
   * que allá. Una caja entera arriba o abajo del rayo, o entera a la izquierda de q, no cambia la cuenta.
   */
  function dentroCon(t, p, q) {
    const n = p.length, pila = [t];
    let d = false;
    while (pila.length) {
      const c = pila.pop();
      if (q[1] < c.y0 || q[1] >= c.y1 || q[0] > c.x1 + 1e-6) continue;
      if (c.h) { pila.push(c.h[0], c.h[1]); continue; }
      for (let k = c.i0; k < c.i1; k++) {
        const a = p[(k + 1) % n], b = p[k];
        if (a[1] > q[1] !== b[1] > q[1] && q[0] < ((b[0] - a[0]) * (q[1] - a[1])) / (b[1] - a[1]) + a[0]) d = !d;
      }
    }
    return d;
  }
  /**
   * Un contorno listo para preguntar muchas veces si un punto cae adentro: devuelve q => G.dentro(q, p), con el índice de
   * p. La respuesta es la misma, punto por punto. Sirve cuando se pregunta por miles de puntos contra un contorno de miles
   * de puntos (A.sePisan con los aros de una lámpara).
   */
  G.dentroDe = function (p) {
    const t = arbol(p);
    return t ? (q) => dentroCon(t, p, q) : () => false;
  };

  /**
   * Cuánto material queda entre dos contornos cerrados: la menor distancia de un borde al otro, en mm. Da 0 si se cruzan, y
   * casi 0 si se tocan. No dice si uno está dentro del otro: eso es `G.dentro`.
   *
   * Es lo mismo que medir cada par de tramos (separacionTodos): 0 si algún par se cruza, y si no, la menor distancia de un
   * vértice de uno a un tramo del otro. Con contornos grandes, cada pregunta va por el índice.
   */
  G.separacion = function (a, b) {
    if (a.length * b.length <= MUCHOS) return separacionTodos(a, b);
    const ta = arbol(a), tb = arbol(b);
    for (let i = 0; i < a.length; i++) if (cruzaAlguno(tb, b, a[i], a[(i + 1) % a.length])) return 0;
    let menor = Infinity;
    for (const q of a) menor = masCerca(tb, b, q, menor);
    for (const q of b) menor = masCerca(ta, a, q, menor);
    return menor;
  };
  /**
   * Un hueco bien puesto: entero dentro del contorno y sin tocar el borde. Un «hueco» que toca el borde no es un hueco, es
   * una muesca, y va en el contorno: con él pegado al borde no hay cómo triangular la cara (sale con un triángulo de menos,
   * que en el 3D se ve como un hoyo) ni cómo cortarlo.
   */
  G.huecoDentro = function (hueco, contorno) {
    if (!hueco || hueco.length < 3 || !contorno || contorno.length < 3) return false;
    const t = hueco.length * contorno.length > MUCHOS ? arbol(contorno) : null;
    return hueco.every((q) => (t ? dentroCon(t, contorno, q) : G.dentro(q, contorno))) && G.separacion(hueco, contorno) > G.JUNTA;
  };

  /**
   * La x donde la arista a→b cruza la altura y. Siempre se calcula desde la punta de más abajo: así el mismo cruce da el
   * mismo número lo pida quien lo pida. La cara y la pared de una pieza comparten ese vértice, y tiene que ser idéntico.
   */
  function cruceX(a, b, y) {
    if (a[1] > b[1]) [a, b] = [b, a];
    if (y <= a[1]) return a[0];
    if (y >= b[1]) return b[0];
    return a[0] + ((b[0] - a[0]) * (y - a[1])) / (b[1] - a[1]);
  }
  /** Las alturas donde pasa algo: la y de cada vértice, sin repetir y en orden. */
  function alturas(aros) {
    const ys = [];
    for (const aro of aros) for (const q of aro) ys.push(q[1]);
    ys.sort((a, b) => a - b);
    return ys.filter((y, i) => i === 0 || y - ys[i - 1] > 1e-9);
  }
  const unicos = (xs) => xs.sort((a, b) => a - b).filter((x, i) => i === 0 || x - xs[i - 1] > 1e-9);
  // Un contorno curvo trae miles de alturas. Recorrerlas todas por cada punto o por cada arista eran millones de vueltas, y
  // como las alturas van en orden y sin repetir (`alturas`), se busca por mitades: da el mismo lugar.
  /** El primer j con si(ys[j]), o ys.length si ninguno. `si` es falso hasta un punto y verdadero de ahí en adelante. */
  function primera(ys, si) {
    let lo = 0, hi = ys.length;
    while (lo < hi) { const m = (lo + hi) >> 1; if (si(ys[m])) hi = m; else lo = m + 1; }
    return lo;
  }
  /** La franja de una altura: el último k con ys[k] ≤ y + 1e-9, o 0. Lo mismo que avanzar desde abajo de una en una. */
  function franjaDe(ys, y) {
    const v = y + 1e-9;
    return Math.max(0, primera(ys, (x) => !(x <= v)) - 1);
  }
  /**
   * Los mismos aros, con las alturas casi iguales puestas en una sola. Dos puntos de un círculo que deberían estar a la misma
   * altura salen de la cuenta con una diferencia de 1e-15, y las franjas ya los tratan como una sola altura (`alturas`). Si la
   * pared usa la altura de cada punto y la cara usa la de la franja, el mismo vértice queda escrito con dos números: la malla
   * se ve bien y no cierra. Con esto la cara y la pared parten de los mismos números, bit a bit.
   */
  G.alinear = function (aros) {
    const ys = alturas(aros);
    return aros.map((aro) => aro.map((q) => {
      const k = franjaDe(ys, q[1]);
      return ys[k] !== q[1] && Math.abs(ys[k] - q[1]) <= 1e-9 ? [q[0], ys[k]] : q;
    }));
  };

  /**
   * Una cara con huecos, cortada en franjas horizontales. Entre dos alturas seguidas no hay ningún vértice, así que el material
   * es una fila de trapecios: de arista a arista, de dos en dos. No hay puentes ni orejas, y por eso no importa cómo estén
   * puestos los huecos: alineados, en fila o pegados unos a otros.
   *
   * (Antes cada hueco se unía al borde con un puente y el polígono resultante se cortaba por orejas. Con muchos huecos en fila
   * los puentes caían unos sobre otros y la cara salía con triángulos de más o de menos: el hoyo triangular de la caja y los
   * 441 cm² que le sobraban al asiento del banco. pruebas/recetas.mjs mide el área de cada cara para que no vuelva.)
   *
   * Los bordes de arriba y de abajo de cada trapecio se parten en todos los puntos que hay en esa altura. Sin eso, el vértice
   * de un trapecio caería en medio del borde de su vecino, y por esa costura se ve el fondo.
   */
  function franjas(aros) {
    const ys = alturas(aros);
    const aristas = [];
    for (const aro of aros) {
      for (let i = 0; i < aro.length; i++) {
        const a = aro[i], b = aro[(i + 1) % aro.length];
        if (Math.abs(a[1] - b[1]) > 1e-9) aristas.push(a[1] < b[1] ? [a, b] : [b, a]);
      }
    }
    const enY = ys.map(() => []), tramos = [];
    // Las aristas que cruzan cada franja. Como las franjas van subiendo, se llevan las que ya empezaron y todavía no
    // terminan, en vez de mirar todas las aristas en cada franja. Salen en el orden de `aristas`, igual que filtrándolas.
    const porAbajo = [];
    for (let i = 0; i < aristas.length; i++) if (aristas[i][0][1] <= Infinity && aristas[i][1][1] >= -Infinity) porAbajo.push(i);
    porAbajo.sort((i, j) => aristas[i][0][1] - aristas[j][0][1]);
    let sigue = 0, abiertas = [];
    for (let k = 0; k + 1 < ys.length; k++) {
      const y0 = ys[k], y1 = ys[k + 1], ym = (y0 + y1) / 2;
      while (sigue < porAbajo.length && aristas[porAbajo[sigue]][0][1] <= ym) abiertas.push(porAbajo[sigue++]);
      abiertas = abiertas.filter((i) => !(aristas[i][1][1] < ym));
      const vivas = abiertas.filter((i) => aristas[i][0][1] <= ym && aristas[i][1][1] >= ym).sort((i, j) => i - j)
        .map((i) => { const [a, b] = aristas[i]; return { x0: cruceX(a, b, y0), x1: cruceX(a, b, y1) }; })
        .sort((u, v) => u.x0 + u.x1 - (v.x0 + v.x1));
      for (let i = 0; i + 1 < vivas.length; i += 2) {
        tramos.push({ k, izq: vivas[i], der: vivas[i + 1] });
        enY[k].push(vivas[i].x0, vivas[i + 1].x0);
        enY[k + 1].push(vivas[i].x1, vivas[i + 1].x1);
      }
    }
    for (const aro of aros) for (const q of aro) enY[franjaDe(ys, q[1])].push(q[0]);
    for (let k = 0; k < enY.length; k++) enY[k] = unicos(enY[k]);

    const puntos = [], indice = new Map(), triangulos = [];
    const pon = (x, y) => {
      const clave = x + "," + y;
      if (!indice.has(clave)) { indice.set(clave, puntos.length); puntos.push([x, y]); }
      return indice.get(clave);
    };
    for (const t of tramos) {
      const y0 = ys[t.k], y1 = ys[t.k + 1];
      const abajo = enY[t.k].filter((x) => x >= t.izq.x0 - 1e-9 && x <= t.der.x0 + 1e-9).map((x) => pon(x, y0));
      const arriba = enY[t.k + 1].filter((x) => x >= t.izq.x1 - 1e-9 && x <= t.der.x1 + 1e-9).map((x) => pon(x, y1));
      // Como un cierre: se avanza por el borde que tenga el próximo punto más a la izquierda. El trapecio es convexo, así
      // que cualquier orden da triángulos válidos; este los deja parejos.
      let i = 0, j = 0;
      while (i + 1 < abajo.length || j + 1 < arriba.length) {
        const porAbajo = j + 1 >= arriba.length || (i + 1 < abajo.length && puntos[abajo[i + 1]][0] <= puntos[arriba[j + 1]][0]);
        if (porAbajo) { triangulos.push(abajo[i], abajo[i + 1], arriba[j]); i++; }
        else { triangulos.push(abajo[i], arriba[j + 1], arriba[j]); j++; }
      }
    }
    return { puntos, triangulos, ys };
  }

  /**
   * Triangula una cara, con huecos o sin ellos, por franjas (ver arriba). La respuesta trae `ys`, las alturas de las franjas,
   * para que la pared se parta en los mismos puntos (G.partir).
   *
   * (Antes una cara sin huecos se cortaba por orejas. Cuando el contorno tiene puntos en una misma recta, como los dedos de
   * una caja, el lado de un triángulo pasaba por encima de otro vértice sin detenerse en él. El área daba bien y en pantalla
   * no se notaba, pero la malla no cerraba: 4 de los 17 cuerpos de los ejemplos. Un sólido que no cierra no se puede imprimir.)
   * @returns {{puntos: Array, triangulos: Array<number>, ys: Array<number>}}
   */
  G.triangular = function (contorno, huecos) {
    const p = G.orientar(contorno, true).slice();
    // Un hueco que toca el borde o se sale no es un hueco: se deja fuera antes que romper la cara.
    // (`armable.js` rechaza esa receta y dice por qué; esto es para que, igual, lo que se dibuje no mienta de otra forma.)
    const hs = (huecos || []).filter((h) => G.huecoDentro(h, p));
    return franjas([p, ...hs]);
  };
  /**
   * La arista a→b partida en las alturas `ys` que la cruzan: [a, …, b]. Son los mismos puntos que usa la cara. `ys` va en
   * orden y sin repetir, como la da G.triangular: las que caen entre las dos puntas son un tramo seguido.
   */
  G.partir = function (a, b, ys) {
    if (!ys || !ys.length) return [a, b];
    const lo = Math.min(a[1], b[1]), hi = Math.max(a[1], b[1]);
    const desde = primera(ys, (y) => y > lo + 1e-9), hasta = primera(ys, (y) => !(y < hi - 1e-9));
    const medios = ys.slice(desde, Math.max(desde, hasta)).map((y) => [cruceX(a, b, y), y]);
    if (a[1] > b[1]) medios.reverse();
    return [a, ...medios, b];
  };

  /* ---------- Extrusión ---------- */

  /**
   * Una pieza plana en 3D: cara de arriba en z = grueso, cara de abajo en z = 0, y las paredes del contorno y de cada hueco.
   * Devuelve vértices intercalados: posición (3), normal (3), cara (1: 1 arriba, 0 canto, -1 abajo).
   * @param {Object} pieza {contorno, huecos, grueso, cuerda}
   */
  G.extruir = function (pieza) {
    const grueso = pieza.grueso > 0 ? pieza.grueso : 1;
    const cuerda = pieza.cuerda || G.CUERDA;
    const borde = G.leerContorno(pieza.contorno, { cuerda });
    if (borde.length < 3) return new Float32Array(0);
    // Un hueco que toca el borde no se dibuja (ver G.huecoDentro): ni su pared ni su vacío.
    const [fuera, ...huecos] = G.alinear([borde,
      ...(pieza.huecos || []).map((h) => G.leerContorno(h, { cuerda })).filter((h) => G.huecoDentro(h, borde))]);

    const v = [];
    const pon = (x, y, z, nx, ny, nz, cara) => v.push(x, y, z, nx, ny, nz, cara);

    // Las caras primero: si se cortaron en franjas, las paredes se parten en esas mismas alturas para compartir sus vértices.
    const { puntos, triangulos, ys } = G.triangular(fuera, huecos);

    // Paredes. El contorno exterior mira hacia afuera; los huecos, hacia adentro.
    const pared = (p, haciaAfuera) => {
      const N = p.length;
      for (let i = 0; i < N; i++) {
        let nx = p[(i + 1) % N][1] - p[i][1], ny = -(p[(i + 1) % N][0] - p[i][0]);
        const l = Math.hypot(nx, ny) || 1;
        nx = (nx / l) * (haciaAfuera ? 1 : -1);
        ny = (ny / l) * (haciaAfuera ? 1 : -1);
        const tramo = G.partir(p[i], p[(i + 1) % N], ys);
        for (let j = 0; j + 1 < tramo.length; j++) {
          const a = tramo[j], b = tramo[j + 1];
          const q = [[a, 0], [b, 0], [b, grueso], [a, grueso]];
          for (const k of [0, 1, 2, 0, 2, 3]) {
            const [pt, z] = q[k];
            pon(pt[0], pt[1], z, nx, ny, 0, 0);
          }
        }
      }
    };
    pared(G.orientar(fuera, true), true);
    for (const h of huecos) pared(G.orientar(h, false), false);

    // Caras: la de arriba con los triángulos tal cual, la de abajo con el orden invertido para que mire al otro lado.
    for (let i = 0; i < triangulos.length; i += 3) {
      const t = [triangulos[i], triangulos[i + 1], triangulos[i + 2]];
      for (const k of t) pon(puntos[k][0], puntos[k][1], grueso, 0, 0, 1, 1);
      for (const k of [t[0], t[2], t[1]]) pon(puntos[k][0], puntos[k][1], 0, 0, 0, -1, -1);
    }
    return new Float32Array(v);
  };

  G.POR_VERTICE = 7;        // posición (3) + normal (3) + cara (1)

  /* ---------- Los materiales de una receta ---------- */

  // Un proyecto puede tener piezas de más de un material y de más de un grueso: una lámpara con la base de terciado y la
  // pantalla de acrílico. `material` es el de las piezas que no dicen otro. `materiales` (opcional) trae los demás, cada
  // uno con su clave, y una pieza nombra el suyo con `material`. Lo valida bin/receta_formato.py (material_de); aquí está
  // para que cada motor lo pregunte de la misma manera. Vive en este archivo porque plano.js y adornos.js, que el catálogo
  // lleva copiados, cargan solo este.

  const _dato = (clave, m) => ({ clave, tipo: m && m.tipo, grueso: m && m.grueso, plancha: m && m.plancha });
  const _otros = (r) => (r && r.materiales && typeof r.materiales === "object" && !Array.isArray(r.materiales) ? r.materiales : {});

  /**
   * Los materiales de la receta, el principal primero: [{clave, tipo, grueso, plancha}]. La clave del principal es "".
   * Nunca lanza: lo que no se entiende se salta.
   */
  G.materiales = function (receta) {
    const ms = [_dato("", (receta || {}).material)];
    for (const [clave, m] of Object.entries(_otros(receta))) if (m && typeof m === "object") ms.push(_dato(clave, m));
    return ms;
  };

  /**
   * El material de una pieza (la pieza o su id): {clave, tipo, grueso, plancha}. Una pieza sin `material`, o con una clave
   * que la receta no trae, va en el principal.
   */
  G.materialDe = function (receta, pieza) {
    const r = receta || {};
    const p = typeof pieza === "string" ? (Array.isArray(r.piezas) ? r.piezas : []).find((x) => x && x.id === pieza) : pieza;
    const clave = p && typeof p.material === "string" ? p.material : "";
    const otros = _otros(r);
    const m = clave && Object.prototype.hasOwnProperty.call(otros, clave) ? otros[clave] : null;
    return m && typeof m === "object" ? _dato(clave, m) : _dato("", r.material);
  };

  /** ¿La receta trae piezas de más de un material o de más de un grueso? */
  G.variosMateriales = (receta) => G.materiales(receta).length > 1;

  /**
   * La receta partida por material: [{clave, tipo, grueso, plancha, receta}]. Cada `receta` es la misma con solo las
   * piezas de ese material, sus copias en el ensamble y ese material como `material`: una receta de un solo material, la
   * que ya sabe revisar y cortar cada motor. Sin `armado` ni `extras`, que son del proyecto entero. Un material sin
   * piezas no sale. Con un solo material devuelve la receta tal cual, sin copiarla.
   */
  G.porMaterial = function (receta) {
    const ms = G.materiales(receta);
    if (ms.length < 2) return [{ ...ms[0], receta }];
    const piezas = Array.isArray(receta.piezas) ? receta.piezas : [];
    const ensamble = Array.isArray(receta.ensamble) ? receta.ensamble : [];
    const partes = [];
    for (const m of ms) {
      const suyas = piezas.filter((p) => p && G.materialDe(receta, p).clave === m.clave);
      if (!suyas.length) continue;
      const ids = new Set(suyas.map((p) => p.id));
      const r = { ...receta, material: { tipo: m.tipo, grueso: m.grueso, plancha: m.plancha },
        piezas: suyas.map((p) => { const q = { ...p }; delete q.material; return q; }),
        ensamble: ensamble.filter((e) => e && ids.has(e.pieza)) };
      delete r.materiales; delete r.armado; delete r.extras;
      partes.push({ ...m, receta: r });
    }
    return partes;
  };

  globalThis.TallaGeo = G;
})();
