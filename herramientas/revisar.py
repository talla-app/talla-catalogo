#!/usr/bin/env python3
"""Revisa que el catálogo esté entero. Lo corre el workflow «Revisar» en cada cambio. Solo biblioteca estándar.

  python3 herramientas/revisar.py <raíz del catálogo>

Sale con 1 y dice qué falta si:
- una copia de un archivo de Talla (los formatos, el paquete, el catálogo, el motor que dibuja los planos) no es la de
  Talla: su huella está en `conocidos.json`;
- un proyecto publicado no pasa el formato, se llama como un ejemplo de Talla, o le falta su foto;
- una foto trae algo más que la imagen (la ubicación o los datos de la cámara), o no es de ningún proyecto;
- una página de la galería, un plano o un índice no es el que sale de los proyectos (alguien lo cambió a mano);
- `aprendizaje/reglas.json` no pasa el formato, o nombra una regla o un tipo de objeto que Talla no conoce;
- la cuenta de una regla no es la suma de sus cuentas por tipo (alguien cambió un número a mano);
- `aprendizaje/index.json` no es el que sale del archivo (la app rechaza un archivo cuya huella no calza).
"""
import hashlib
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import aprendizaje_formato as formato  # noqa: E402
import catalogo  # noqa: E402
import foto_formato  # noqa: E402
import proyecto_formato  # noqa: E402
import recibir_proyecto  # noqa: E402
import sumar_aporte  # noqa: E402


def _leer(ruta):
    try:
        with open(ruta, "rb") as f:
            return f.read()
    except OSError:
        return None


def de_proyectos(raiz):
    """Los problemas de los proyectos publicados, sus fotos, sus páginas y sus índices."""
    p = []
    talla = sumar_aporte.de_talla(raiz)
    hay = recibir_proyecto.publicados(raiz)
    p += [f"proyectos: «{i}» es el nombre de un ejemplo que viene con Talla" for i in hay if i in talla.get("ejemplos", [])]
    indices = {}
    for tid, modulo in (("proyectos", proyecto_formato), ("fotos", foto_formato)):
        t = recibir_proyecto.tipo(raiz, tid)
        indices[tid], malos = catalogo.generar(raiz, t, modulo)
        p += malos
        crudo = _leer(os.path.join(raiz, t["indice"]))
        try:
            al_dia = crudo is not None and json.loads(crudo.decode("utf-8")) == indices[tid]
        except ValueError:
            al_dia = False
        if not al_dia:
            p.append(f"{t['indice']} no está al día: python3 herramientas/revisar.py . --indice")
    buenos = {x["id"] for x in indices["proyectos"]["proyectos"]}
    fotos = {x["id"] for x in indices["fotos"]["fotos"]}
    p += [f"fotos/{i}.json: no es la foto de ningún proyecto" for i in sorted(fotos - buenos)]
    p += [f"proyectos: a «{i}» le falta su foto chica (fotos/{i}.json)" for i in sorted(buenos - fotos)]
    grande = foto_formato.FOTO
    for i in sorted(buenos):
        crudo = _leer(os.path.join(raiz, recibir_proyecto.GALERIA, i, "foto.jpg"))
        try:
            limpia = crudo is not None and foto_formato.limpiar(crudo, grande["lado"], grande["peso"])[0] == crudo
        except foto_formato.FotoMala:
            limpia = False
        if not limpia:
            p.append(f"galeria/{i}/foto.jpg: falta, o trae algo más que la imagen")
    # La galería tiene solo lo que sale de los proyectos: su portada, y por proyecto su página, sus planos y su foto.
    paginas = {}
    if not p:
        try:
            paginas = recibir_proyecto.paginas(raiz)
        except (OSError, ValueError, KeyError, TypeError) as e:
            p.append(f"no pude armar las páginas de la galería: {e}")
    for rel, texto in paginas.items():
        if _leer(os.path.join(raiz, *rel.split("/"))) != texto.encode("utf-8"):
            p.append(f"{rel} no está al día: python3 herramientas/revisar.py . --indice")
    esperados = set(paginas) | {f"{recibir_proyecto.GALERIA}/{i}/foto.jpg" for i in buenos}
    base = os.path.join(raiz, recibir_proyecto.GALERIA)
    for carpeta, _, archivos in os.walk(base) if not p else []:
        for a in archivos:
            rel = os.path.relpath(os.path.join(carpeta, a), raiz).replace(os.sep, "/")
            if rel not in esperados:
                p.append(f"{rel}: sobra (en galeria/ va solo lo que sale de los proyectos)")
    return p


def problemas(raiz):
    p = []
    talla = sumar_aporte.de_talla(raiz)
    for nombre, huella in sorted(talla.get("copias", {}).items()):
        crudo = _leer(os.path.join(raiz, "herramientas", nombre))
        if crudo is None or hashlib.sha256(crudo).hexdigest() != huella:
            p.append(f"herramientas/{nombre} no es la copia de Talla (bin/{nombre})")
    for nombre, huella in sorted(talla.get("copias_motor", {}).items()):
        crudo = _leer(os.path.join(raiz, "herramientas", "motor", nombre))
        if crudo is None or hashlib.sha256(crudo).hexdigest() != huella:
            p.append(f"herramientas/motor/{nombre} no es la copia de Talla (ui/motor/{nombre})")
    with open(os.path.join(raiz, "herramientas", "aprendizaje_formato.py"), "rb") as f:
        if hashlib.sha256(f.read()).hexdigest() != talla.get("formato_sha256"):
            p.append("herramientas/aprendizaje_formato.py no es la copia de Talla (bin/aprendizaje_formato.py)")
    p += de_proyectos(raiz)
    ruta = os.path.join(raiz, "aprendizaje", formato.ID + ".json")
    try:
        with open(ruta, encoding="utf-8") as f:
            datos = json.load(f)
    except (OSError, ValueError) as e:
        return p + [f"aprendizaje/reglas.json no se puede leer: {e}"]
    malos = formato.validar(datos)
    if malos:
        return p + ["aprendizaje/reglas.json: " + m for m in malos]
    reglas, tipos = set(talla["reglas"]), set(talla["tipos"])
    p += [f"aprendizaje/reglas.json: Talla no conoce la regla «{r}»" for r in datos["reglas"] if r not in reglas]
    for tipo, cuentas in datos["tipos"].items():
        if tipo not in tipos:
            p.append(f"aprendizaje/reglas.json: Talla no conoce el tipo «{tipo}»")
        p += [f"aprendizaje/reglas.json: Talla no conoce la regla «{r}»" for r in cuentas if r not in reglas]
    suma = {}
    for cuentas in datos["tipos"].values():
        for regla, n in cuentas.items():
            suma[regla] = suma.get(regla, 0) + n
    if suma != {r: n for r, n in datos["reglas"].items() if n}:
        p.append("aprendizaje/reglas.json: la cuenta de una regla no es la suma de sus cuentas por tipo")
    t = catalogo.armar_tipo("aprendizaje", dict(talla["catalogo"]))
    indice, malos = catalogo.generar(raiz, t, formato)
    p += malos
    try:
        with open(os.path.join(raiz, t["indice"]), encoding="utf-8") as f:
            if json.load(f) != indice:
                p.append("aprendizaje/index.json no está al día: python3 herramientas/revisar.py . --indice")
    except (OSError, ValueError):
        p.append("falta aprendizaje/index.json: python3 herramientas/revisar.py . --indice")
    return p


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        raise SystemExit(__doc__)
    if "--indice" in sys.argv:
        malos = sumar_aporte.armar_indice(args[0]) + recibir_proyecto.armar_paginas(args[0]) + recibir_proyecto.armar_indices(args[0])
        if malos:
            raise SystemExit("\n".join("✗ " + m for m in malos))
    malos = problemas(args[0])
    for m in malos:
        print("✗ " + m)
    if malos:
        raise SystemExit(1)
    print("✓ El catálogo está entero.")
