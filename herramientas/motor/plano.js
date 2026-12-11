// El plano cotado de una pieza: lo que llevas al taller para marcar, revisar o cortar a mano si te falla la máquina.
//
// Dibuja en SVG, en milímetros reales (1 unidad = 1 mm), a partir de la misma receta y el mismo motor que el 3D: si el visor y
// el plano no dicen lo mismo, es que uno de los dos está mal, y las pruebas lo cachan (pruebas/plano.mjs).
//
// Qué se cota, y por qué tan poco: un plano con todas las medidas no se lee. Va el ancho y el alto de la pieza, dónde empieza
// cada hueco (una cota por posición distinta, no una por hueco) y el tamaño de cada forma de hueco, una sola vez. Lo demás se
// mide con la regla sobre la pieza ya cortada.
//
// Expone globalThis.TallaPlano. En Node: require("ui/motor/geometria.js") primero.
(function () {
  "use strict";
  const G = globalThis.TallaGeo;
  const P = {};

  //: Todo en milímetros de papel. La hoja es A4 apaisada con 10 mm de margen.
  P.HOJA = { ancho: 297, alto: 210, margen: 10 };
  const COTA = 10;        // cuánto se separa del dibujo la primera línea de cota
  const ENTRE = 9;        // y cuánto se separan entre ellas
  const TEXTO = 4.2;      // alto de la letra
  const PIE = 16;         // alto de la viñeta de abajo (nombre, material, escala)

  const redondo = (x) => Math.round(x * 100) / 100;
  /** Una medida como la dice una persona: sin decimales si es redonda, con uno si no. */
  P.medida = (x) => (Math.abs(x - Math.round(x)) < 0.05 ? String(Math.round(x)) : (Math.round(x * 10) / 10).toFixed(1));
  const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");

  /** Las posiciones distintas de una lista, juntando las que están a menos de 0,2 mm, y en orden. */
  function distintas(valores, tope) {
    const fuera = [];
    for (const v of valores.slice().sort((a, b) => a - b)) {
      if (!fuera.length || Math.abs(fuera[fuera.length - 1] - v) > 0.2) fuera.push(v);
    }
    return fuera.slice(0, tope);
  }

  /**
   * Los números del plano de una pieza, sin nada de dibujo: para la pantalla, para las pruebas y para quien quiera otra salida.
   * {ancho, alto, caja, huecos: [{x, y, ancho, alto}], formas: [{ancho, alto, cuantos}], cotasX, cotasY, operaciones}
   * `cotasX` y `cotasY` son distancias desde el borde de abajo a la izquierda, que es desde donde se mide una pieza plana.
   */
  P.medidas = function (receta, pieza) {
    const pts = G.leerContorno(pieza.contorno);
    const caja = G.caja(pts);
    const huecos = (pieza.huecos || []).map((h) => {
      const c = G.caja(G.leerContorno(h));
      return { x: redondo(c.x - caja.x), y: redondo(c.y - caja.y), ancho: redondo(c.ancho), alto: redondo(c.alto) };
    });
    // Las formas de hueco que se repiten se cotan una sola vez: «4 huecos de 15 × 60».
    const formas = [];
    for (const h of huecos) {
      const igual = formas.find((f) => Math.abs(f.ancho - h.ancho) < 0.2 && Math.abs(f.alto - h.alto) < 0.2);
      if (igual) igual.cuantos++;
      else formas.push({ ancho: h.ancho, alto: h.alto, cuantos: 1, ejemplo: h });
    }
    return {
      ancho: redondo(caja.ancho),
      alto: redondo(caja.alto),
      caja,
      // El material de la pieza: con varios materiales, cada pieza tiene el suyo y su grueso.
      material: G.materialDe(receta, pieza).tipo,
      grueso: G.materialDe(receta, pieza).grueso,
      cantidad: pieza.cantidad,
      huecos,
      formas,
      cotasX: distintas(huecos.map((h) => h.x), 8),
      cotasY: distintas(huecos.map((h) => h.y), 8),
      operaciones: (pieza.operaciones || []).map((o) => ({ tipo: o.tipo, fresa: o.fresa, profundidad: o.profundidad })),
    };
  };

  /** La escala a la que la pieza entra en la hoja: 1 (tamaño real) o 1 en `divisor`. Nunca se agranda una pieza. */
  /** Cuánto papel se lleva la banda de cotas de cada lado: la de la pieza entera más una por cada posición de hueco. */
  function banda(cuantas) {
    return COTA + ENTRE * cuantas + TEXTO;
  }

  P.escala = function (m) {
    const util = { ancho: P.HOJA.ancho - 2 * P.HOJA.margen - banda(m.cotasY.length),
                   alto: P.HOJA.alto - 2 * P.HOJA.margen - PIE - banda(m.cotasX.length) };
    const cabe = Math.min(util.ancho / Math.max(m.ancho, 1), util.alto / Math.max(m.alto, 1));
    if (cabe >= 1) return 1;
    // Divisores que una persona entiende y puede comprobar con una regla.
    for (const d of [1.5, 2, 2.5, 3, 4, 5, 7.5, 10, 15, 20, 25, 50, 100]) if (1 / d <= cabe) return 1 / d;
    return cabe;
  };

  // ── Dibujo ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
  // Todo pasa por `pt`: del contorno (y hacia arriba, origen en la esquina de abajo a la izquierda de la pieza) al papel (y
  // hacia abajo). No se voltea el SVG con un transform porque el texto saldría espejado.

  function flecha(a, b) {
    // Una punta de flecha de 2 mm sobre la línea a→b, dibujada en b.
    const [dx, dy] = [b[0] - a[0], b[1] - a[1]];
    const l = Math.hypot(dx, dy) || 1;
    const [ux, uy] = [dx / l, dy / l];
    const [px, py] = [-uy, ux];
    const p1 = [b[0] - ux * 2.4 + px * 0.9, b[1] - uy * 2.4 + py * 0.9];
    const p2 = [b[0] - ux * 2.4 - px * 0.9, b[1] - uy * 2.4 - py * 0.9];
    return `<path class="punta" d="M${redondo(b[0])} ${redondo(b[1])}L${redondo(p1[0])} ${redondo(p1[1])}L${redondo(p2[0])} ${redondo(p2[1])}Z"/>`;
  }

  function cota(a, b, texto, { vertical } = {}) {
    const linea = `<path class="cota" d="M${redondo(a[0])} ${redondo(a[1])}L${redondo(b[0])} ${redondo(b[1])}"/>`;
    const medio = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    const giro = vertical ? ` transform="rotate(-90 ${redondo(medio[0])} ${redondo(medio[1])})"` : "";
    const dy = vertical ? -1.6 : -1.6;
    return `${linea}${flecha(b, a)}${flecha(a, b)}` +
      `<text class="num" x="${redondo(medio[0])}" y="${redondo(medio[1] + dy)}"${giro}>${esc(texto)}</text>`;
  }

  /**
   * El plano de una pieza, en SVG. `textos` trae las frases ya traducidas: el motor no sabe de idiomas.
   *   textos = {pieza, material, huecos, escala, cantidad, real}
   */
  P.svg = function (receta, pieza, textos) {
    const t = textos || {};
    const m = P.medidas(receta, pieza);
    const e = P.escala(m);
    const [W, H] = [P.HOJA.ancho, P.HOJA.alto];
    // La pieza, ya escalada, centrada en lo que queda de hoja después de los márgenes, las cotas y el pie.
    const dibujo = { ancho: m.ancho * e, alto: m.alto * e };
    // Las bandas de cotas solo ocupan papel si hay cotas: una pieza sin huecos se dibuja centrada de verdad.
    const [bx, by] = [banda(m.cotasY.length), banda(m.cotasX.length)];
    const zona = { x: P.HOJA.margen + bx, y: P.HOJA.margen,
                   ancho: W - 2 * P.HOJA.margen - bx, alto: H - 2 * P.HOJA.margen - PIE - by };
    const ox = zona.x + (zona.ancho - dibujo.ancho) / 2;
    const oy = zona.y + (zona.alto - dibujo.alto) / 2;
    const pt = (p) => [redondo(ox + (p[0] - m.caja.x) * e), redondo(oy + dibujo.alto - (p[1] - m.caja.y) * e)];
    const camino = (puntos, clase) =>
      `<path class="${clase}" d="${puntos.map((p, i) => (i ? "L" : "M") + pt(p).join(" ")).join("")}Z"/>`;

    const partes = [];
    partes.push(camino(G.leerContorno(pieza.contorno), "pieza"));
    for (const h of pieza.huecos || []) partes.push(camino(G.leerContorno(h), "hueco"));
    // La capa creativa: un calado se ve como un hueco (atraviesa), un grabado como una línea fina sobre la cara.
    const Ad = globalThis.TallaAdornos;
    if (Ad) {
      for (const c of Ad.calados(pieza)) partes.push(camino(G.leerContorno(c), "hueco calado"));
      for (const g of Ad.grabados(pieza)) partes.push(camino(G.leerContorno(g.contorno), "grabado"));
    }

    // Los recorridos que no son el contorno: una cajera o una ranura se ve como línea de puntos.
    for (const o of pieza.operaciones || []) {
      if (Array.isArray(o.ruta) && o.ruta.length > 1) {
        partes.push(`<path class="ruta" d="${o.ruta.map((p, i) => (i ? "L" : "M") + pt(p).join(" ")).join("")}"/>`);
      }
      for (const q of o.puntos || []) {
        const [x, y] = pt(q);
        partes.push(`<circle class="centro" cx="${x}" cy="${y}" r="1.6"/><path class="centro" d="M${x - 2.6} ${y}h5.2M${x} ${y - 2.6}v5.2"/>`);
      }
    }

    // Las cotas: abajo el ancho y dónde empieza cada hueco; a la izquierda el alto y lo mismo en vertical.
    const abajo = oy + dibujo.alto;
    partes.push(cota([ox, abajo + COTA], [ox + dibujo.ancho, abajo + COTA], P.medida(m.ancho)));
    m.cotasX.forEach((x, i) => {
      const xx = ox + x * e;
      partes.push(`<path class="guia" d="M${redondo(xx)} ${redondo(abajo)}V${redondo(abajo + COTA + ENTRE * (i + 1))}"/>`);
      partes.push(cota([ox, abajo + COTA + ENTRE * (i + 1)], [xx, abajo + COTA + ENTRE * (i + 1)], P.medida(x)));
    });
    partes.push(cota([ox - COTA, oy + dibujo.alto], [ox - COTA, oy], P.medida(m.alto), { vertical: true }));
    m.cotasY.forEach((y, i) => {
      const yy = oy + dibujo.alto - y * e;
      const xx = ox - COTA - ENTRE * (i + 1);
      partes.push(`<path class="guia" d="M${redondo(ox)} ${redondo(yy)}H${redondo(xx)}"/>`);
      partes.push(cota([xx, oy + dibujo.alto], [xx, yy], P.medida(y), { vertical: true }));
    });

    // El tamaño de los huecos NO va encima del dibujo: un hueco de 15 mm no tiene dónde poner «15 × 60» sin taparse. Va en la
    // viñeta, contado por forma («6 huecos de 15 × 60 mm»), que es como se lee de verdad. La frase la arma la interfaz, con
    // `medidas().formas`, porque el motor no traduce.

    const pieY = H - P.HOJA.margen - PIE;
    const linea = (x, y, clase, texto) => `<text class="${clase}" x="${x}" y="${y}">${esc(texto)}</text>`;
    partes.push(`<path class="marco" d="M${P.HOJA.margen} ${redondo(pieY)}H${W - P.HOJA.margen}"/>`);
    partes.push(linea(P.HOJA.margen, redondo(pieY + 6.5), "titulo", t.pieza || pieza.id));
    partes.push(linea(P.HOJA.margen, redondo(pieY + 13), "suave",
      [t.material, t.huecos].filter(Boolean).join("  ·  ")));
    partes.push(linea(W - P.HOJA.margen, redondo(pieY + 6.5), "titulo fin", t.cantidad || ""));
    partes.push(linea(W - P.HOJA.margen, redondo(pieY + 13), "suave fin", e === 1 ? (t.real || "") : (t.escala || "")));

    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" width="${W}mm" height="${H}mm" class="plano"
      role="img" aria-label="${esc(t.pieza || pieza.id)}"><g>${partes.join("")}</g></svg>`;
  };

  globalThis.TallaPlano = P;
  if (typeof module !== "undefined" && module.exports) module.exports = P;
})();
