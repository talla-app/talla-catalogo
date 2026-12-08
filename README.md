# Catálogo de Talla

Lo que la comunidad de [Talla](https://github.com/talla-app/talla) comparte. Guarda dos cosas:

- **Los proyectos de la comunidad**: lo que alguien diseñó, cortó y armó, con la foto de cómo quedó. Están en la
  [galería](galeria/README.md), y cualquiera los baja desde la app para hacerlos en su máquina.
- **El aprendizaje de la comunidad**: en qué reglas fallan los diseños que hace la IA. Con eso, la Talla de cada persona que
  se conecta le avisa a su IA, antes de diseñar, dónde se equivocan los diseños de todos.

[English below](#talla-catalogue).

## Los proyectos

### Qué se guarda

Por cada proyecto, tres cosas:

- `proyectos/<tipo>/<id>.json`: la **receta**. Son solo datos: el material, las piezas con sus medidas, la unión, el ensamble
  y los pasos del armado. No trae código G: cada Talla lo escribe y lo revisa para su propia máquina.
- `fotos/<id>.json`: la foto chica que se ve en la galería de la app.
- `galeria/<id>/`: la foto grande, el plano cotado de cada pieza (`planos/<pieza>.svg`) y una página para leer el proyecto
  aquí, en GitHub.

`proyectos/index.json` lleva un resumen de cada uno (nombre, tipo, material, piezas, autor). La app lee ese resumen para
mostrar la galería y baja la receta entera solo del proyecto que la persona elige.

### Cómo llega un proyecto

1. En Talla, abres un proyecto tuyo que ya está guardado y no tiene nada pendiente, y aprietas «Publícalo».
2. Eliges la foto. Talla la vuelve a dibujar: sale sin la ubicación ni los datos de la cámara, y más chica.
3. Talla arma un archivo en la carpeta del proyecto: `<id>-talla.zip`. Trae la receta, la foto y la foto chica. Nada más.
4. Talla abre un formulario de GitHub en tu navegador. Arrastras el archivo y lo envías tú, con tu cuenta. Talla no envía
   nada sola.
5. Un programa de este repo revisa el paquete, dibuja el plano de cada pieza desde la receta y deja todo en un pull
   request.
6. Una persona del proyecto mira la foto y el texto. Si lo aprueba, el proyecto aparece en la galería.

### Qué se revisa

- Del formulario se lee una sola cosa: la dirección del archivo adjunto. Tiene que ser un adjunto de GitHub.
- El paquete trae exactamente tres archivos, cada uno con su tope de peso. Nunca se extrae al disco.
- La receta pasa el mismo formato que usa la app (`herramientas/receta_formato.py`). Lo que no está en su lista blanca no
  entra.
- Cada foto se arma de nuevo y queda solo la imagen. Es la segunda limpieza: la primera la hizo la app.
- El autor es la cuenta de GitHub de quien envió el formulario. Lo que diga el paquete no cuenta.
- Nada del paquete se ejecuta. Si algo falla, el aviso se cierra con una frase fija: ningún texto del paquete llega a un
  comentario.
- La página de cada proyecto se escribe con el texto escapado: un nombre no puede volverse un enlace ni una mención.
- Los planos no vienen en el paquete. Los dibuja este repo desde la receta, con el mismo motor de la app
  (`herramientas/planos.mjs` y `herramientas/motor/`). Después otro programa, en otro lenguaje, lee cada dibujo ya escrito
  con una lista blanca: un plano trae solo líneas, números y el nombre de la pieza. Sin enlaces, sin imágenes y sin código.

### Los límites

- La revisión automática no sabe si la foto es del proyecto ni si muestra algo privado. Por eso lo aprueba una persona.
- Nadie probó el diseño por ti. Talla lo revisa contra tu máquina antes de dejarte guardar el código, y la primera vez se
  corre en el aire.
- Un proyecto publicado no se actualiza: si lo publicas de nuevo, entra como otro, con un número al final del nombre.
- Para sacar un proyecto, abre un aviso. Quien mantiene revierte su commit.

### La licencia de los proyectos

El diseño y la foto de cada proyecto son de quien los publicó, con licencia
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es): puedes hacerlo, cambiarlo y venderlo, si dices de quién es.
La persona lo acepta en el formulario antes de enviar.

## El aprendizaje

### Qué se guarda

Solo números. El archivo es [`aprendizaje/reglas.json`](aprendizaje/reglas.json):

```json
{"formato": 1, "id": "reglas", "aportes": 12,
 "reglas": {"caja-sin-espiga": 31, "fresa-no-entra": 12},
 "tipos": {"lampara-techo": {"fresa-no-entra": 7}, "banco": {"no-aguanta": 4}}}
```

- `reglas`: el nombre de cada regla y cuántas veces falló.
- `tipos`: lo mismo, separado por tipo de objeto.
- `aportes`: cuántas veces alguien compartió.

**No se guarda** ningún diseño, ninguna frase de lo que alguien le pidió a su IA, ningún nombre y ninguna medida. El archivo
no acepta texto: el formato rechaza cualquier campo que no sea uno de estos.

El texto de cada regla no está aquí. Lo escribe la app, con los números de sus motores. De este archivo sale solo **cuáles**
reglas decirle a la IA. Por eso un texto que llega de internet nunca entra al pedido de nadie.

### Cómo llega un aporte

1. En Talla, en Ajustes, te conectas al aprendizaje de la comunidad. Conectarse solo descarga este archivo: no envía nada.
2. Si quieres compartir, Talla te muestra el texto exacto que va a salir. Tiene esta forma: `lampara-techo.fresa-no-entra:2`.
3. Talla abre un formulario de GitHub en tu navegador, con ese texto ya escrito.
4. Lo envías tú, con tu cuenta de GitHub. Queda público, a tu nombre. Talla no envía nada sola.
5. Un programa de este repo lee esa línea, la suma al archivo y cierra el aviso.

### Los límites

- Entra solo lo que nombra una regla y un tipo de objeto que Talla conoce ([`herramientas/conocidos.json`](herramientas/conocidos.json)).
- Cada par `tipo.regla` de un aporte suma 3 como máximo.
- Una regla llega al pedido de los demás desde 4 veces. Un solo aporte no alcanza.
- Cada aporte es un commit que nombra su aviso. Para deshacer uno, se revierte ese commit.
- Lo peor que logra alguien que abusa: que la IA de los demás reciba una regla de la app que no era la más útil. No puede
  meter un texto propio.

### Cómo lo usa Talla

Talla baja `aprendizaje/index.json` y `aprendizaje/reglas.json` desde `raw.githubusercontent.com`, solo si la persona se
conectó. Revisa el tamaño, la huella SHA-256 y el formato antes de aceptar el archivo. En cada pedido a la IA van las reglas
en que más fallaron los diseños de esa persona y, además, hasta 3 de la comunidad: primero las del tipo de objeto elegido.
Los proyectos y sus fotos se bajan igual: con tope de peso, huella y formato.

## Para quien mantiene

```bash
python3 herramientas/revisar.py .                  # el catálogo está entero
python3 herramientas/revisar.py . --indice         # vuelve a armar los índices, las páginas de la galería y los planos
python3 -m unittest discover -s pruebas -v         # las pruebas (no tocan internet)
```

- En `herramientas/`, estos archivos vienen de Talla y no se editan aquí: `conocidos.json`, `aprendizaje_formato.py`,
  `foto_formato.py`, `paquete.py`, `proyecto_formato.py`, `receta_formato.py` y `catalogo.py` (la pieza «catalogo» de
  [Pieza](https://github.com/pieza-app/pieza)). También `herramientas/motor/` (`geometria.js`, `adornos.js` y `plano.js`):
  es el motor que dibuja los planos. Cuando Talla agrega una regla o un tipo, o cambia un formato o el motor, en el repo de
  Talla se corre `python3 herramientas/conocidos.py --copiar <este repo>/herramientas` y eso entra aquí por un pull request.
  `revisar.py` falla si una copia no es la misma.
- `aprendizaje/reglas.json`, los índices, las páginas de `galeria/` y los planos no se editan a mano: `revisar.py` falla si
  algo no calza.
- Los planos se dibujan con `node`, sin instalar nada. Los equipos de GitHub Actions ya lo traen. Sin `node`, `revisar.py`
  lo dice y falla.
- El repo necesita dos etiquetas: `aprendizaje` y `proyecto`. Cada formulario pone la suya y cada workflow corre solo con
  ella.
- El workflow «Aprendizaje» sube commits a `main` con el token de GitHub Actions. Una regla de rama que pida pull request
  para todo lo bloquea.
- El workflow «Proyecto» nunca escribe en `main`: sube una rama `proyecto-<n>` y abre un pull request. Para eso el repo
  necesita, en Settings → Actions → General, «Allow GitHub Actions to create and approve pull requests».
- Un pull request que abre GitHub Actions no dispara el workflow «Revisar». La revisión ya corrió antes de subir la rama
  (`proponer_proyecto.sh`). Para verla de nuevo en el pull request, córrela a mano sobre esa rama (Actions → Revisar →
  Run workflow).
- Antes de juntar un proyecto, sigue la lista del pull request: la foto es del proyecto y no muestra nada privado, el texto
  se entiende, y el proyecto se abre en Talla.

## Licencia

Las herramientas y el aprendizaje: AGPL-3.0, la misma de Talla. El diseño y la foto de cada proyecto: CC BY 4.0, de quien
los publicó.

---

# Talla catalogue

What the [Talla](https://github.com/talla-app/talla) community shares. It holds two things:

- **Community projects**: what somebody designed, cut and assembled, with a photo of the result. They are in the
  [gallery](galeria/README.md), and anybody can download them from the app and make them on their own machine.
- **The community's learning**: which rules the AI's designs fail. With it, the Talla of each person who connects tells their
  AI, before it designs, where everybody's designs go wrong.

## Projects

### What is stored

Three things per project:

- `proyectos/<kind>/<id>.json`: the **recipe**. Data only: the material, the parts with their sizes, the joint, the assembly
  and the build steps. It has no G-code: each Talla writes and checks it for its own machine.
- `fotos/<id>.json`: the small photo shown in the app's gallery.
- `galeria/<id>/`: the large photo, the dimensioned plan of each part (`planos/<part>.svg`) and a page to read the project
  here, on GitHub.

`proyectos/index.json` holds a summary of each one (name, kind, material, parts, author). The app reads that summary to
show the gallery and downloads the full recipe only for the project the person picks.

### How a project arrives

1. In Talla, you open a project of yours that is saved and has nothing pending, and press “Publish it”.
2. You pick the photo. Talla draws it again: it goes out without the location or the camera data, and smaller.
3. Talla writes a file in the project folder: `<id>-talla.zip`. It holds the recipe, the photo and the small photo. Nothing
   else.
4. Talla opens a GitHub form in your browser. You drag the file in and submit it yourself, with your account. Talla sends
   nothing on its own.
5. A program in this repo checks the package, draws the plan of each part from the recipe and leaves it all in a pull
   request.
6. A person from the project looks at the photo and the text. If they approve it, the project shows up in the gallery.

### What is checked

- One thing is read from the form: the address of the attached file. It must be a GitHub attachment.
- The package holds exactly three files, each with a size limit. It is never extracted to disk.
- The recipe passes the same format the app uses (`herramientas/receta_formato.py`). What is not on its allowlist does not
  get in.
- Each photo is built again and only the image stays. This is the second clean-up: the app did the first.
- The author is the GitHub account that submitted the form. What the package says does not count.
- Nothing in the package is run. If something fails, the issue is closed with a fixed sentence: no text from the package
  reaches a comment.
- Each project page is written with its text escaped: a name cannot become a link or a mention.
- The plans do not come in the package. This repo draws them from the recipe, with the same engine as the app
  (`herramientas/planos.mjs` and `herramientas/motor/`). Then another program, in another language, reads each finished
  drawing against an allowlist: a plan holds only lines, numbers and the name of the part. No links, no images, no code.

### The limits

- The automatic check cannot tell if the photo shows the project or something private. That is why a person approves it.
- Nobody tested the design for you. Talla checks it against your machine before it lets you save the code, and the first
  run is an air cut.
- A published project is not updated: publish it again and it comes in as another one, with a number after its name.
- To take a project down, open an issue. A maintainer reverts its commit.

### The licence of the projects

The design and the photo of each project belong to the person who published them, under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): you can make it, change it and sell it, if you say whose it is.
The person accepts this in the form before they submit.

## Learning

### What is stored

Numbers only. The file is [`aprendizaje/reglas.json`](aprendizaje/reglas.json) (see the example above):

- `reglas`: the name of each rule and how many times it failed.
- `tipos`: the same, split by kind of object.
- `aportes`: how many times somebody shared.

**Not stored**: any design, any sentence somebody wrote to their AI, any name, any measurement. The file takes no text: the
format rejects every field that is not one of these.

The wording of each rule is not here. The app writes it, with the numbers of its own checks. This file only says **which**
rules to tell the AI. That is why text from the internet never enters anybody's request.

### How a contribution arrives

1. In Talla, in Settings, you connect to the community's learning. Connecting only downloads this file: it sends nothing.
2. If you want to share, Talla shows you the exact text that will go out. It looks like this: `lampara-techo.fresa-no-entra:2`.
3. Talla opens a GitHub form in your browser, with that text already filled in.
4. You submit it, with your GitHub account. It is public, under your name. Talla sends nothing on its own.
5. A program in this repo reads that line, adds it to the file and closes the issue.

### The limits

- Only a rule and a kind of object that Talla knows get in ([`herramientas/conocidos.json`](herramientas/conocidos.json)).
- Each `kind.rule` pair of a contribution adds 3 at most.
- A rule reaches other people's requests from 4 counts. One contribution alone is not enough.
- Each contribution is a commit that names its issue. To undo one, revert that commit.
- The worst an abuser can do: other people's AI gets a rule from the app that was not the most useful one. They cannot put
  in text of their own.

### How Talla uses it

Talla downloads `aprendizaje/index.json` and `aprendizaje/reglas.json` from `raw.githubusercontent.com`, only if the person
connected. It checks the size, the SHA-256 hash and the format before it accepts the file. Each request to the AI carries
the rules that person's designs failed most and, on top, up to 3 from the community: first those of the chosen kind of object.
Projects and their photos are downloaded the same way: with a size limit, a hash and a format.

## For maintainers

```bash
python3 herramientas/revisar.py .                  # the catalogue is whole
python3 herramientas/revisar.py . --indice         # rebuild the indexes, the gallery pages and the plans
python3 -m unittest discover -s pruebas -v         # the tests (they never touch the internet)
```

- In `herramientas/`, these files come from Talla. Do not edit them here: `conocidos.json`, `aprendizaje_formato.py`,
  `foto_formato.py`, `paquete.py`, `proyecto_formato.py`, `receta_formato.py` and `catalogo.py` (the «catalogo» piece of
  [Pieza](https://github.com/pieza-app/pieza)). Also `herramientas/motor/` (`geometria.js`, `adornos.js` and `plano.js`):
  the engine that draws the plans. When Talla adds a rule or a kind, or changes a format or the engine, run
  `python3 herramientas/conocidos.py --copiar <this repo>/herramientas` in the Talla repo and open a pull request here.
  `revisar.py` fails if a copy is not the same.
- Do not edit `aprendizaje/reglas.json`, the indexes, the pages in `galeria/` or the plans by hand: `revisar.py` fails if
  something does not match.
- The plans are drawn with `node`, with nothing to install. GitHub Actions runners already have it. Without `node`,
  `revisar.py` says so and fails.
- The repo needs two labels: `aprendizaje` and `proyecto`. Each form sets its own and each workflow runs only with it.
- The «Aprendizaje» workflow pushes commits to `main` with the GitHub Actions token. A branch rule that requires a pull
  request for everything blocks it.
- The «Proyecto» workflow never writes to `main`: it pushes a branch `proyecto-<n>` and opens a pull request. For that the
  repo needs, in Settings → Actions → General, “Allow GitHub Actions to create and approve pull requests”.
- A pull request opened by GitHub Actions does not trigger the «Revisar» workflow. The check already ran before the branch
  was pushed (`proponer_proyecto.sh`). To see it again on the pull request, run it by hand on that branch (Actions →
  Revisar → Run workflow).
- Before you merge a project, follow the list in the pull request: the photo shows the project and nothing private, the text
  makes sense, and the project opens in Talla.

## Licence

The tools and the learning: AGPL-3.0, the same as Talla. The design and the photo of each project: CC BY 4.0, by the person
who published them.
