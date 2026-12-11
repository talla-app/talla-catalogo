#!/usr/bin/env python3
"""Recibe un proyecto que alguien publicó desde Talla. Lo corre el workflow «Proyecto» cuando llega un formulario.

  CUERPO="<el texto del formulario>" AUTOR="<la cuenta de GitHub>" python3 herramientas/recibir_proyecto.py <raíz>

Solo biblioteca estándar. Todo lo que llega es de afuera y se trata como datos:

- Del texto del formulario se lee UNA cosa: la dirección del archivo que la persona arrastró. Tiene que ser un adjunto de
  GitHub (`https://github.com/user-attachments/files/…zip`); cualquier otra dirección no se abre.
- El archivo se baja con un tope de peso y solo desde GitHub. Nunca se extrae al disco: `paquete.leer` lo abre en memoria,
  exige que traiga exactamente la receta, la foto y la foto chica, valida la receta con el formato de Talla y vuelve a armar
  cada foto dejando solo la imagen (sin la ubicación ni los datos de la cámara).
- El autor no sale del paquete: es la cuenta de GitHub de quien envió el formulario.
- Nada del paquete se ejecuta, y ningún texto del paquete llega a un comentario: los motivos de rechazo son frases fijas.

Si todo pasa, escribe el proyecto en sus carpetas y vuelve a armar los índices y las páginas de la galería, con el plano de
cada pieza. Los planos no vienen en el paquete: los dibuja este catálogo desde la receta, con el motor de Talla
(`planos.mjs`, con node), y Python revisa cada dibujo antes de guardarlo. No lo publica: el workflow lo deja en un pull
request, y una persona lo mira antes de juntarlo.

Le dice al workflow cómo le fue en `$GITHUB_OUTPUT`: `recibido=si` e `id=<id>`, o `recibido=no` y `motivo=<frase>`. Sale con
1 solo si el catálogo mismo está roto. Dejarlo en una rama es de `proponer_proyecto.sh`.
"""
import base64
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import catalogo  # noqa: E402
import foto_formato  # noqa: E402
import paquete  # noqa: E402
import proyecto_formato  # noqa: E402
import sumar_aporte  # noqa: E402

#: Lo más largo que se lee del formulario.
MAX_CUERPO = 20000
#: Un adjunto de GitHub. Es la única dirección que se abre.
ENLACE = re.compile(r"https://github\.com/user-attachments/files/[0-9]{1,12}/[A-Za-z0-9._-]{1,120}\.zip")
ESPERA = 30
GALERIA = "galeria"
#: La carpeta de los planos de un proyecto, dentro de su carpeta de la galería: uno por pieza distinta.
PLANOS = "planos"
#: Cuánto se espera a que node dibuje todos los planos, y lo más que pesa uno.
ESPERA_PLANOS = 120
MAX_PLANO = 600 * 1024
#: Lo único que lleva un plano: estas partes de SVG con estos atributos. Sin enlaces, sin imágenes y sin código.
PLANO_PARTES = frozenset({"svg", "style", "rect", "g", "path", "circle", "text"})
PLANO_ATRIBUTOS = frozenset({"viewBox", "width", "height", "class", "role", "aria-label", "d", "cx", "cy", "r", "x", "y",
                             "transform"})
_SVG = "{http://www.w3.org/2000/svg}"
#: La licencia con que se publican el diseño y la foto. La acepta la persona en el formulario.
LICENCIA = "CC BY 4.0"
LICENCIA_ENLACE = "https://creativecommons.org/licenses/by/4.0/deed.es"

SIN_PAQUETE = ("No encontré el paquete. Arrastra al formulario el archivo que termina en `-talla.zip`, "
               "espera a que termine de subir y envíalo de nuevo.")
VARIOS = "Llegó más de un archivo. Va un proyecto por formulario."
NO_BAJA = "No pude bajar el archivo que subiste. Prueba a enviarlo de nuevo."
NO_ES = "El archivo no es un paquete de Talla, o está dañado. Ármalo de nuevo desde la app, con «Publícalo»."
RECETA = ("El proyecto del paquete no pasa la revisión del formato. Ábrelo en Talla, guárdalo de nuevo "
          "y arma el paquete otra vez.")
FOTO = "La foto del paquete no pasa la revisión. Arma el paquete de nuevo desde la app, con otra foto si hace falta."
CUENTA = "No pude leer la cuenta de GitHub de quien envía."
SIN_NOMBRE = "Ya hay demasiados proyectos con ese mismo nombre. Cámbiale el nombre al tuyo y publícalo de nuevo."


class Rechazo(Exception):
    """El paquete no entra. El motivo es una frase FIJA de este archivo: nunca lleva texto de quien lo mandó."""


# ── Del formulario al archivo ────────────────────────────────────────────────────────────────────────────────────────────────

def enlace(cuerpo):
    """La dirección del adjunto. Exactamente una; lo demás del texto no se mira."""
    if not isinstance(cuerpo, str):
        raise Rechazo(SIN_PAQUETE)
    hallados = sorted(set(ENLACE.findall(cuerpo[:MAX_CUERPO])))
    if not hallados:
        raise Rechazo(SIN_PAQUETE)
    if len(hallados) > 1:
        raise Rechazo(VARIOS)
    return hallados[0]


def permitido(url):
    """¿Se puede abrir? Solo https, y solo GitHub (también adonde GitHub redirige un adjunto)."""
    try:
        u = urllib.parse.urlsplit(url)
        puerto = u.port
    except ValueError:
        return False
    sitio = (u.hostname or "").lower()
    return (u.scheme == "https" and puerto in (None, 443) and not u.username and not u.password
            and (sitio == "github.com" or sitio.endswith(".githubusercontent.com")))


class _SoloGitHub(urllib.request.HTTPRedirectHandler):
    max_redirections = 4

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not permitido(newurl):
            raise urllib.error.URLError("el adjunto redirige fuera de GitHub")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def bajar(url, tope=paquete.MAX_PAQUETE):
    """Los bytes del adjunto, hasta `tope`. No manda ninguna credencial."""
    if not permitido(url):
        raise Rechazo(NO_BAJA)
    pedido = urllib.request.Request(url, headers={"User-Agent": "talla-catalogo", "Accept": "application/octet-stream"})
    try:
        with urllib.request.build_opener(_SoloGitHub).open(pedido, timeout=ESPERA) as r:
            datos = r.read(tope + 1)
    except (urllib.error.URLError, OSError, ValueError):
        raise Rechazo(NO_BAJA) from None
    if len(datos) > tope:
        raise Rechazo(NO_ES)
    return datos


# ── Del archivo al catálogo ──────────────────────────────────────────────────────────────────────────────────────────────────

def tipo(raiz, tid):
    """Un tipo del catálogo como lo conoce Talla (herramientas/conocidos.json)."""
    return catalogo.armar_tipo(tid, dict(sumar_aporte.de_talla(raiz)[tid]))


def publicados(raiz):
    """Los proyectos que hay: {id: (categoria, ruta)}."""
    r, base = {}, os.path.join(raiz, "proyectos")
    for cat in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        carpeta = os.path.join(base, cat)
        if os.path.isdir(carpeta):
            for x in sorted(os.listdir(carpeta)):
                if x.endswith(".json"):
                    r[x[:-5]] = (cat, os.path.join(carpeta, x))
    return r


def id_libre(raiz, ident):
    """Un id que no sea de otro proyecto publicado ni de un ejemplo que viene con Talla."""
    usados = set(publicados(raiz)) | set(sumar_aporte.de_talla(raiz).get("ejemplos", []))
    if ident not in usados and len(ident) <= 60:
        return ident
    base = ident[:56].rstrip("-")
    for n in range(2, 100):
        if f"{base}-{n}" not in usados:
            return f"{base}-{n}"
    raise Rechazo(SIN_NOMBRE)


def armar_indices(raiz):
    """Vuelve a escribir proyectos/index.json y fotos/index.json. Devuelve los problemas ([] si quedó bien)."""
    problemas = []
    for tid, modulo in (("proyectos", proyecto_formato), ("fotos", foto_formato)):
        t = tipo(raiz, tid)
        os.makedirs(os.path.join(raiz, t["carpeta"]), exist_ok=True)
        datos, malos = catalogo.generar(raiz, t, modulo)
        problemas += malos
        if not malos:
            sumar_aporte.escribir(os.path.join(raiz, t["indice"]), datos)
    return problemas


def _escribir(ruta, datos):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "wb") as f:
        f.write(datos)


def recibir(raiz, crudo, autor):
    """Deja en el catálogo el proyecto del paquete `crudo`, a nombre de `autor`. Devuelve su id."""
    if not isinstance(autor, str) or not re.fullmatch(proyecto_formato.AUTOR, autor):
        raise Rechazo(CUENTA)
    try:
        p = paquete.leer(crudo)
    except paquete.PaqueteMalo as e:
        m = str(e)
        raise Rechazo(FOTO if m.startswith(("la foto", "la miniatura")) else RECETA if m.startswith(("el proyecto", "la receta"))
                      else NO_ES) from None
    receta = dict(p["receta"])
    receta["id"] = id_libre(raiz, receta["id"])
    receta["autor"] = autor
    ident, categoria = receta["id"], receta.get("categoria")
    foto = {"formato": foto_formato.FORMATO, "id": ident, "jpeg": base64.b64encode(p["miniatura"]).decode("ascii")}
    if proyecto_formato.validar(receta) or categoria not in proyecto_formato.CATEGORIAS:
        raise Rechazo(RECETA)
    if foto_formato.validar(foto):
        raise Rechazo(FOTO)
    texto = (json.dumps(receta, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    if len(texto) > tipo(raiz, "proyectos")["max_bytes"]:
        raise Rechazo(RECETA)
    _escribir(os.path.join(raiz, "proyectos", categoria, ident + ".json"), texto)
    _escribir(os.path.join(raiz, "fotos", ident + ".json"), (json.dumps(foto, indent=1) + "\n").encode("ascii"))
    _escribir(os.path.join(raiz, GALERIA, ident, "foto.jpg"), p["foto"])
    problemas = armar_paginas(raiz) + armar_indices(raiz)
    if problemas:
        raise SystemExit("no pude armar el catálogo: " + "; ".join(problemas))
    return ident


# ── Los planos ───────────────────────────────────────────────────────────────────────────────────────────────────────────────
# Uno dibuja y otro revisa. `planos.mjs` dibuja con el motor de Talla; `plano_malo` lee el SVG ya escrito con una lista blanca
# y no conoce al que dibuja.

def plano_malo(svg):
    """Por qué un plano no se guarda ("" si está bien)."""
    if not isinstance(svg, str) or not svg.strip() or len(svg.encode("utf-8")) > MAX_PLANO:
        return "viene vacío o pesa demasiado"
    if "<!" in svg or "<?" in svg:
        return "trae algo que un plano no lleva"
    try:
        raiz = ET.fromstring(svg)
    except ET.ParseError:
        return "no es un SVG entero"
    if raiz.tag != _SVG + "svg":
        return "no es un SVG"
    for parte in raiz.iter():
        nombre = parte.tag[len(_SVG):] if isinstance(parte.tag, str) and parte.tag.startswith(_SVG) else ""
        if nombre not in PLANO_PARTES or not set(parte.attrib) <= PLANO_ATRIBUTOS:
            return "trae algo que un plano no lleva"
        if nombre == "style" and re.search(r"url|@|\\|expression|<", parte.text or "", re.I):
            return "trae un estilo que un plano no lleva"
    return ""


def planos(recetas):
    """El plano de cada pieza de cada receta: {id del proyecto: {id de la pieza: svg}}.

    Las recetas van a node por la entrada estándar, nunca como argumento, y node no recibe nada del entorno salvo el PATH."""
    if not recetas:
        return {}
    try:
        r = subprocess.run(["node", os.path.join(AQUI, "planos.mjs")], input=json.dumps(recetas).encode("utf-8"),
                           stdout=subprocess.PIPE, timeout=ESPERA_PLANOS, check=False,
                           env={"PATH": os.environ.get("PATH", "")})
    except FileNotFoundError:
        raise ValueError("falta node: los planos los dibuja el motor de Talla") from None
    except subprocess.TimeoutExpired:
        raise ValueError("los planos demoraron demasiado") from None
    if r.returncode != 0:
        raise ValueError("node no pudo dibujar los planos")
    todos = json.loads(r.stdout.decode("utf-8"))
    salida = {}
    for receta in recetas:
        suyos = todos.get(receta["id"]) if isinstance(todos, dict) else None
        if not isinstance(suyos, dict) or sorted(suyos) != sorted(p["id"] for p in receta["piezas"]):
            raise ValueError(f"los planos de «{receta['id']}» no son los de sus piezas")
        for pieza, svg in suyos.items():
            malo = plano_malo(svg)
            if malo:
                raise ValueError(f"el plano de «{pieza}» de «{receta['id']}» {malo}")
        salida[receta["id"]] = suyos
    return salida


# ── Las páginas que se leen en GitHub ────────────────────────────────────────────────────────────────────────────────────────
# El texto de una receta lo escribió una persona que no conocemos. En una página va de modo que no haga nada: ni enlaces, ni
# imágenes, ni títulos, ni menciones. El formato de la receta ya no deja pasar < > { } \ ` ni saltos de línea.

_MD = re.compile(r"([\\`*_{}\[\]()#+!|~<>@:&$^])")


def md(texto):
    """Un texto de la receta, para Markdown: cada signo que Markdown entiende queda como letra."""
    return re.sub(r"(?i)(www)\.", r"\1\\.", _MD.sub(r"\\\1", str(texto)))


def _es(textos):
    return textos.get("es", "") if isinstance(textos, dict) else ""


def pagina(receta):
    """La página de un proyecto (galeria/<id>/README.md): la foto, los datos, los pasos y el plano de cada pieza."""
    m, piezas = receta["material"], receta["piezas"]
    cortes = sum(p["cantidad"] for p in piezas)
    filas = [("Tipo", md(receta["categoria"]))]
    if receta.get("estilo"):
        filas.append(("Estilo", md(receta["estilo"])))
    filas += [("Material", f"{md(m['tipo'])} de {m['grueso']:g} mm"),
              ("Plancha", f"{m['plancha'][0]:g} × {m['plancha'][1]:g} mm"),
              ("Unión", md(receta["union"])),
              ("Piezas", f"{cortes} por cortar, {len(piezas)} distintas"),
              ("Lo publicó", f"[@{receta['autor']}](https://github.com/{receta['autor']})")]
    lineas = [f"# {md(_es(receta['nombre']))}", ""]
    aviso = proyecto_formato.basado_en(receta)
    if aviso:
        # Lo que copia lo escribió la persona: va como texto, igual que el nombre.
        lineas += [f"> {md(aviso)}", ""]
    lineas += ["![La foto de quien lo hizo](foto.jpg)", ""]
    if _es(receta.get("descripcion")):
        lineas += [md(_es(receta["descripcion"])), ""]
    lineas += ["| | |", "|---|---|"] + [f"| {k} | {v} |" for k, v in filas] + [""]
    extras = receta.get("extras") or []
    if extras:
        lineas += ["## Además lleva", "", "La CNC no corta esto: se compra o se corta a mano.", ""]
        lineas += [f"- {x['cantidad']} × {md(x['forma'])} de {md(x['material'])}, de {x['largo']:g} mm" for x in extras] + [""]
    pasos = sorted(receta.get("armado") or [], key=lambda a: a["paso"])
    if pasos:
        lineas += ["## Cómo se arma", ""] + [f"{i}. {md(_es(a['texto']))}" for i, a in enumerate(pasos, 1)] + [""]
    # El id de una pieza son minúsculas, números y guiones: se puede escribir tal cual, y es el nombre de su plano.
    lineas += ["## Los planos", "",
               "Una hoja por pieza distinta, en A4 apaisada, con su escala abajo a la derecha. Los dibuja este catálogo desde "
               "la receta, con el mismo motor de Talla. Para imprimirlos, baja el proyecto en Talla y aprieta «Imprime los "
               "planos».", ""]
    for p in piezas:
        cuantas = "se corta 1" if p["cantidad"] == 1 else f"se cortan {p['cantidad']} iguales"
        lineas += [f"**{p['id']}** · {cuantas}", "", f"![El plano de {p['id']}]({PLANOS}/{p['id']}.svg)", ""]
    lineas += ["## Para hacerlo", "",
               "Abre [Talla](https://github.com/talla-app/talla), entra a «Mira los de la comunidad» y aprieta «Descárgalo» en este "
               "proyecto. Talla te muestra el 3D, los planos de cada pieza y la lista de compra, y revisa el diseño contra tu "
               "máquina antes de dejarte guardar el código. La primera vez, córrelo en el aire.", "",
               "Open it in [Talla](https://github.com/talla-app/talla): “See what the community made” → “Download it”.", "",
               f"La receta: [`{receta['id']}.json`](../../proyectos/{receta['categoria']}/{receta['id']}.json) · "
               f"Diseño y foto de [@{receta['autor']}](https://github.com/{receta['autor']}), con licencia "
               f"[{LICENCIA}]({LICENCIA_ENLACE})."]
    return "\n".join(lineas) + "\n"


def portada(recetas):
    """La portada de la galería (galeria/README.md): cada proyecto con su foto."""
    lineas = ["# Galería", "",
              "Proyectos que hizo y publicó la comunidad de [Talla](https://github.com/talla-app/talla). Cada uno trae la foto de "
              "cómo quedó, el plano de cada pieza, su material y sus pasos. Se bajan desde la app, en «Mira los de la "
              "comunidad».", "",
              "Projects built and published by the Talla community. Download them from the app.", ""]
    if not recetas:
        lineas += ["Todavía no hay ninguno. El tuyo puede ser el primero: en Talla, abre un proyecto que ya hayas hecho y "
                   "aprieta «Publícalo».", ""]
    for r in recetas:
        # En la etiqueta va solo el id (minúsculas, números y guiones): el nombre que escribió la persona va abajo, como texto.
        lineas += [f'<a href="{r["id"]}/"><img src="{r["id"]}/foto.jpg" width="260" alt="{r["id"]}"></a>', "",
                   f"**[{md(_es(r['nombre']))}]({r['id']}/)** · {md(r['categoria'])}, {md(r['material']['tipo'])} de "
                   f"{r['material']['grueso']:g} mm · @{r['autor']}", ""]
        aviso = proyecto_formato.basado_en(r)
        if aviso:
            lineas += [md(aviso), ""]
    return "\n".join(lineas).rstrip("\n") + "\n"


def paginas(raiz):
    """Lo que tiene que haber en galeria/, además de las fotos: {ruta relativa: texto}. Sale entero de las recetas
    publicadas: la portada, y por proyecto su página y el plano de cada pieza."""
    recetas = []
    for ident, (_, ruta) in sorted(publicados(raiz).items()):
        with open(ruta, encoding="utf-8") as f:
            recetas.append(json.load(f))
    r = {f"{GALERIA}/README.md": portada(recetas)}
    dibujos = planos(recetas)
    for receta in recetas:
        r[f"{GALERIA}/{receta['id']}/README.md"] = pagina(receta)
        for pieza, svg in dibujos[receta["id"]].items():
            r[f"{GALERIA}/{receta['id']}/{PLANOS}/{pieza}.svg"] = svg
    return r


def armar_paginas(raiz):
    """Vuelve a escribir las páginas de la galería. Devuelve los problemas ([] si quedó bien)."""
    try:
        todas = paginas(raiz)
    except (OSError, ValueError, KeyError, TypeError) as e:
        return [f"no pude armar las páginas de la galería: {e}"]
    for rel, texto in todas.items():
        _escribir(os.path.join(raiz, *rel.split("/")), texto.encode("utf-8"))
    return []


def anotar(**pares):
    """Lo que el workflow lee después. Los valores son un id ya validado o una frase fija: una línea, sin nada de afuera."""
    ruta = os.environ.get("GITHUB_OUTPUT")
    if ruta:
        with open(ruta, "a", encoding="utf-8") as f:
            for k, v in pares.items():
                f.write(f"{k}={v}\n")


def principal(raiz):
    try:
        ident = recibir(raiz, bajar(enlace(os.environ.get("CUERPO", ""))), os.environ.get("AUTOR", ""))
    except Rechazo as e:
        anotar(recibido="no", motivo=str(e))
        print("No entró: " + str(e))
        return
    anotar(recibido="si", id=ident)
    print("Recibido: " + ident)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    principal(sys.argv[1])
