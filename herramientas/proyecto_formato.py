#!/usr/bin/env python3
"""Un proyecto de la comunidad: una receta (bin/receta_formato.py) que alguien publicó, con su nombre de GitHub en «autor».

Es el validador del tipo «proyectos» del catálogo (app.json → catalogo.tipos). Una copia igual vive en el repo del catálogo.

Acepta dos cosas, y nada más:
- el proyecto entero: una receta del formato de hoy que pasa `receta_formato.validar`, con su «autor»;
- su resumen, que es lo que va en el índice del catálogo: solo los campos de `RESUMEN`, revisados con las mismas reglas.
  Con el resumen se arma la tarjeta de la galería sin bajar la receta. Así el índice pesa poco aunque haya muchos proyectos.
"""
import re

import receta_formato

FORMATO = receta_formato.FORMATO
CATEGORIAS = receta_formato.CATEGORIAS
CAMPOS = receta_formato.CAMPOS
#: Lo que lleva la entrada del índice (el repo del catálogo arma su índice con esta lista: herramientas/conocidos.json).
RESUMEN = ("formato", "id", "categoria", "estilo", "nombre", "descripcion", "material", "materiales", "union", "autor")
#: Lo que dice receta_formato.validar de un material que no usa ninguna pieza.
SIN_PIEZAS = "ninguna pieza va en este material"
#: Una réplica (el campo «replica» de la receta) copia el diseño de otra persona o de una marca: no entra al catálogo.
REPLICA = "Es una réplica de un diseño de otra persona o marca: no se publica como tuyo."
#: Un nombre de usuario de GitHub: letras, números y guiones, hasta 39.
AUTOR = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?"


def validar(obj):
    """Los problemas de un proyecto del catálogo o de su resumen ([] si sirve). Nunca lanza."""
    if not isinstance(obj, dict):
        return ["no es un objeto"]
    p = []
    if obj.get("formato") != FORMATO or isinstance(obj.get("formato"), bool):
        p.append("formato")
    if not isinstance(obj.get("autor"), str) or not re.fullmatch(AUTOR, obj["autor"]):
        p.append("autor")
    if "replica" in obj:
        p.append(REPLICA)
    problemas = receta_formato.validar(obj)
    if set(obj) <= set(RESUMEN):
        # El resumen no trae piezas ni ensamble: de la receta se le exigen solo sus propios campos. Sin piezas, ningún
        # material de «materiales» lo usa una pieza: eso se revisa en el proyecto entero.
        problemas = [x for x in problemas if re.split(r"[.\[: ]", x, maxsplit=1)[0] in RESUMEN
                     and not x.endswith(SIN_PIEZAS)]
    return p + [x for x in problemas if x not in p]


def resumen(receta):
    """La entrada del índice de un proyecto entero."""
    return {k: receta[k] for k in RESUMEN if k in receta}
