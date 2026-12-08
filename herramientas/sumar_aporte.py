#!/usr/bin/env python3
"""Suma un aporte al aprendizaje de la comunidad. Lo corre el workflow cuando llega un formulario. Solo biblioteca estándar.

  CUERPO="<el texto del formulario>" python3 herramientas/sumar_aporte.py <raíz del catálogo>

El texto del formulario es de afuera: aquí se trata como datos. Se busca UNA línea con la forma «tipo.regla:veces,…» y nada
más se lee. De esa línea entra solo lo que nombra una regla y un tipo de objeto que Talla conoce (herramientas/conocidos.json),
y cada par suma a lo más `TOPE_POR_APORTE`. Nunca se ejecuta nada del texto y nunca se guarda una palabra de él.

Escribe `aprendizaje/reglas.json` y vuelve a armar `aprendizaje/index.json` (con su huella, que es lo que revisa la app antes
de aceptar el archivo). Sale con 1 solo si el catálogo mismo está roto. Guardar el cambio en git es de `guardar_aporte.sh`.
"""
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import aprendizaje_formato as formato  # noqa: E402
import catalogo  # noqa: E402

#: Lo más largo que se lee del formulario. Un aporte de verdad mide mucho menos.
MAX_CUERPO = 20000
LINEA = re.compile(rf"{formato.PAR}(?:,{formato.PAR})*")


def aporte_del_cuerpo(cuerpo):
    """Los pares del formulario: {(tipo, regla): veces}. La primera línea que es un aporte, entera; lo demás no se mira."""
    if not isinstance(cuerpo, str):
        return {}
    for linea in cuerpo[:MAX_CUERPO].splitlines():
        limpia = linea.strip().strip("`").replace(" ", "")
        if limpia and len(limpia) <= formato.MAX_TEXTO and LINEA.fullmatch(limpia):
            return formato.leer_aporte(limpia)
    return {}


def de_talla(raiz):
    """Lo que Talla le dice al catálogo (herramientas/conocidos.json, que escribe Talla): los nombres que conoce y cómo es
    el tipo «aprendizaje» en su app.json."""
    with open(os.path.join(raiz, "herramientas", "conocidos.json"), encoding="utf-8") as f:
        return json.load(f)


def conocidos(raiz):
    d = de_talla(raiz)
    return set(d["reglas"]), set(d["tipos"])


def escribir(ruta, obj):
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n")


def armar_indice(raiz):
    """Vuelve a escribir aprendizaje/index.json. Devuelve los problemas ([] si quedó bien)."""
    t = catalogo.armar_tipo("aprendizaje", dict(de_talla(raiz)["catalogo"]))
    datos, problemas = catalogo.generar(raiz, t, formato)
    if not problemas:
        escribir(os.path.join(raiz, t["indice"]), datos)
    return problemas


def sumar(raiz, cuerpo):
    """Suma el aporte de `cuerpo` al catálogo en `raiz`. Devuelve (sumó, cuántos pares entraron)."""
    ruta = os.path.join(raiz, "aprendizaje", formato.ID + ".json")
    with open(ruta, encoding="utf-8") as f:
        antes = json.load(f)
    problemas = formato.validar(antes)
    if problemas:
        raise SystemExit("aprendizaje/reglas.json no pasa el formato: " + "; ".join(problemas))
    reglas, tipos = conocidos(raiz)
    pares = {k: v for k, v in aporte_del_cuerpo(cuerpo).items() if k[0] in tipos and k[1] in reglas}
    despues = formato.sumar(antes, pares, reglas, tipos)
    if despues == antes or formato.validar(despues):
        return False, 0
    escribir(ruta, despues)
    problemas = armar_indice(raiz)
    if problemas:
        escribir(ruta, antes)
        raise SystemExit("no pude armar el índice: " + "; ".join(problemas))
    return True, len(pares)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    sumo, cuantos = sumar(sys.argv[1], os.environ.get("CUERPO", ""))
    print(f"Sumado: {cuantos} pares." if sumo else "No había un aporte que sumar.")
