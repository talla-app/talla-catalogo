// Dibuja el plano cotado de cada pieza de cada proyecto publicado, con el motor de Talla.
//
//   node herramientas/planos.mjs < recetas.json > planos.json
//
// Entra por la entrada estándar una lista de recetas ya validadas. Sale {"<id del proyecto>": {"<id de la pieza>": "<svg>"}}.
//
// Lo llama herramientas/recibir_proyecto.py, que decide dónde queda cada plano y revisa cada SVG antes de guardarlo. Este
// archivo no lee ni escribe archivos, no sale a internet y no recibe nada por argumento.
//
// `motor/` son copias de ui/motor/ de Talla (su huella está en conocidos.json): el plano de la página es el mismo que
// muestra la app. En el plano van solo números, el id de la pieza y palabras de este archivo: ningún texto de los que
// escribió la persona (el nombre, la descripción, los pasos).
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const AQUI = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
for (const parte of ["geometria.js", "adornos.js", "plano.js"]) require(path.join(AQUI, "motor", parte));
const P = globalThis.TallaPlano;

// Los colores de la hoja impresa de Talla (ui/app.css, @media print): negro sobre blanco, se lee igual con GitHub en claro
// y en oscuro. La app pinta el plano con su hoja de estilos; un SVG suelto tiene que traer los suyos.
const ESTILO = [
  ".papel{fill:#fff}",
  "text{font-family:Helvetica,Arial,sans-serif}",
  ".pieza{fill:#f0f0f0;stroke:#000;stroke-width:.5;stroke-linejoin:round}",
  ".hueco{fill:#fff;stroke:#000;stroke-width:.4;stroke-linejoin:round}",
  ".grabado{fill:none;stroke:#444;stroke-width:.35;stroke-linejoin:round;stroke-dasharray:1.2 .7}",
  ".ruta{fill:none;stroke:#444;stroke-width:.3;stroke-dasharray:2 1.5}",
  ".centro{fill:none;stroke:#444;stroke-width:.3}",
  ".cota{fill:none;stroke:#444;stroke-width:.25}",
  ".guia{fill:none;stroke:#444;stroke-width:.2;stroke-dasharray:1 1;opacity:.55}",
  ".punta{fill:#444;stroke:none}",
  ".num{fill:#444;font-size:4.2px;text-anchor:middle}",
  ".marco{fill:none;stroke:#999;stroke-width:.3}",
  ".titulo{fill:#000;font-size:5px}",
  ".suave{fill:#666;font-size:3.8px}",
  ".fin{text-anchor:end}",
].join("");

const cuenta = (n, uno, varios) => (n === 1 ? uno : `${n} ${varios}`);

function plano(receta, pieza) {
  const m = P.medidas(receta, pieza);
  const e = P.escala(m);
  // «6 huecos de 15 × 60 mm», una frase por forma distinta de hueco: en el dibujo no caben sin taparse.
  const huecos = m.formas
    .map((f) => `${cuenta(f.cuantos, "1 hueco", "huecos")} de ${P.medida(f.ancho)} × ${P.medida(f.alto)} mm`)
    .join("  ·  ");
  const svg = P.svg(receta, pieza, {
    pieza: pieza.id,
    huecos,
    material: `${receta.material.tipo} de ${P.medida(receta.material.grueso)} mm`,
    cantidad: cuenta(pieza.cantidad, "1 pieza", "piezas"),
    escala: `Escala 1:${P.medida(1 / e)}`,
    real: "Tamaño real",
  });
  // Los estilos y el papel blanco van justo antes del dibujo.
  const donde = svg.indexOf("<g>");
  if (donde < 0) throw new Error("el plano no tiene la forma que espero");
  return `${svg.slice(0, donde)}<style>${ESTILO}</style><rect class="papel" width="${P.HOJA.ancho}" height="${P.HOJA.alto}"/>${svg.slice(donde)}\n`;
}

let crudo = "";
process.stdin.setEncoding("utf8");
for await (const trozo of process.stdin) crudo += trozo;
const recetas = JSON.parse(crudo);
if (!Array.isArray(recetas)) throw new Error("espero una lista de recetas");
const salida = {};
for (const receta of recetas) {
  const suyos = {};
  for (const pieza of receta.piezas) suyos[pieza.id] = plano(receta, pieza);
  salida[receta.id] = suyos;
}
process.stdout.write(JSON.stringify(salida));
