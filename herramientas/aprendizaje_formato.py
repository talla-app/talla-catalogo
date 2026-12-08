#!/usr/bin/env python3
"""El aprendizaje de la comunidad: en qué reglas fallan los diseños de la IA, y con qué tipo de objeto.

Solo biblioteca estándar, y este archivo no importa nada de la app: el mismo archivo vive en `herramientas/` del repo del
catálogo (`talla-app/talla-catalogo`), que lo usa para sumar cada aporte.

Son NÚMEROS, nunca texto: el nombre de una regla, el nombre de un tipo de objeto y cuántas veces. Lo que la app le dice a la
IA lo escribe la app (bin/receta_formato.py → LECCIONES), con los números de sus motores. De aquí sale solo CUÁLES reglas
decirle. Un texto que llega de internet no entra nunca al pedido.

Lo que se baja (`aprendizaje/reglas.json` en el catálogo):

    {"formato": 1, "id": "reglas", "aportes": 12,
     "reglas": {"caja-sin-espiga": 31, "fresa-no-entra": 12},
     "tipos": {"lampara-techo": {"fresa-no-entra": 7}, "banco": {"no-aguanta": 4}}}

Lo que una persona manda, si quiere (un aporte): «tipo.regla:veces», separados por comas.

    lampara-techo.fresa-no-entra:3,banco.no-aguanta:1

Los nombres se revisan por su forma, no contra una lista: una versión nueva de Talla puede traer una regla o un tipo que esta
no conoce. Quien usa los datos (`mas_fallan`) toma solo los nombres que conoce.
"""
import re

FORMATO = 1
#: El único archivo de este tipo en el catálogo.
ID = "reglas"
CAMPOS = ("formato", "id", "aportes", "reglas", "tipos")
#: La forma de un nombre de regla o de tipo de objeto: minúsculas y guiones, hasta 24 letras.
NOMBRE = r"[a-z](?:[a-z-]{0,22}[a-z])?"
#: Topes del archivo: cuántas reglas y tipos distintos caben, y lo más que cuenta un número.
MAX_REGLAS, MAX_TIPOS, MAX_VECES = 60, 80, 10 ** 9
#: Topes de un aporte: cuántos pares trae, lo más que suma cada par (así una sola persona no mueve la cuenta de todos) y lo
#: más largo que puede ser el texto.
MAX_PARES, TOPE_POR_APORTE, MAX_TEXTO = 80, 3, 4400
#: Un par de un aporte: «tipo.regla:veces».
PAR = rf"({NOMBRE})\.({NOMBRE}):([0-9]{{1,4}})"
#: Para el pedido a la IA: cuántas reglas de la comunidad se suman a las propias, y desde cuántas veces cuenta una. MINIMO es
#: más que TOPE_POR_APORTE a propósito: un solo aporte no alcanza para que una regla llegue al pedido de los demás.
CUANTAS, MINIMO = 3, 4


def _entero(v, tope=MAX_VECES):
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= tope


def _cuentas(d, tope):
    """Los problemas de un {nombre: veces}."""
    if not isinstance(d, dict) or len(d) > tope:
        return ["no es una lista de cuentas, o trae demasiadas"]
    return [f"cuenta rara: {str(k)[:30]}" for k, v in d.items()
            if not isinstance(k, str) or not re.fullmatch(NOMBRE, k) or not _entero(v)]


def validar(obj):
    """Los problemas del archivo de aprendizaje ([] si sirve). No acepta ningún campo de más ni ningún texto."""
    if not isinstance(obj, dict):
        return ["no es un objeto"]
    p = [f"campo desconocido: {str(k)[:30]}" for k in obj if k not in CAMPOS]
    if obj.get("formato", FORMATO) != FORMATO:
        p.append("formato desconocido")
    if obj.get("id") != ID:
        p.append("el id no es «reglas»")
    if not _entero(obj.get("aportes")):
        p.append("«aportes» no es un número")
    p += _cuentas(obj.get("reglas"), MAX_REGLAS)
    tipos = obj.get("tipos")
    if not isinstance(tipos, dict) or len(tipos) > MAX_TIPOS:
        p.append("«tipos» no es una lista de tipos, o trae demasiados")
    else:
        for k, v in tipos.items():
            if not isinstance(k, str) or not re.fullmatch(NOMBRE, k):
                p.append(f"tipo raro: {str(k)[:30]}")
            else:
                p += _cuentas(v, MAX_REGLAS)
    return p


def vacio():
    """El archivo antes del primer aporte."""
    return {"formato": FORMATO, "id": ID, "aportes": 0, "reglas": {}, "tipos": {}}


def leer_aporte(texto):
    """Un aporte («tipo.regla:veces,…») como {(tipo, regla): veces}. Lo que no tiene esa forma se bota, par por par; cada par
    suma a lo más TOPE_POR_APORTE y se leen a lo más MAX_PARES. Con un texto que no es texto, o demasiado largo, {}."""
    r = {}
    if not isinstance(texto, str) or len(texto) > MAX_TEXTO:
        return r
    for par in texto.split(","):
        m = re.fullmatch(PAR, par.strip())
        if not m or int(m.group(3)) < 1:
            continue
        clave = (m.group(1), m.group(2))
        if clave not in r and len(r) >= MAX_PARES:
            continue
        r[clave] = min(TOPE_POR_APORTE, r.get(clave, 0) + int(m.group(3)))
    return r


def escribir_aporte(pares):
    """Al revés: de {(tipo, regla): veces} al texto, ordenado para que el mismo aporte se escriba siempre igual."""
    return ",".join(f"{t}.{r}:{n}" for (t, r), n in sorted(pares.items()) if n >= 1)


def sumar(obj, pares, reglas=None, tipos=None):
    """El archivo con un aporte más. No cambia `obj`. Un aporte vacío no suma nada ni cuenta como aporte. Un nombre nuevo que
    ya no cabe (MAX_REGLAS, MAX_TIPOS) se deja fuera: el archivo no crece sin tope. Con `reglas` y `tipos` (los nombres que
    Talla conoce), un par con otro nombre tampoco entra: así nadie llena el archivo de nombres inventados."""
    nuevo = {"formato": FORMATO, "id": ID, "aportes": obj.get("aportes", 0), "reglas": dict(obj.get("reglas", {})),
             "tipos": {k: dict(v) for k, v in obj.get("tipos", {}).items()}}
    entro = False
    for (tipo, regla), n in sorted(pares.items()):
        n = min(TOPE_POR_APORTE, n)
        if n < 1 or (reglas is not None and regla not in reglas) or (tipos is not None and tipo not in tipos):
            continue
        if regla not in nuevo["reglas"] and len(nuevo["reglas"]) >= MAX_REGLAS:
            continue
        if tipo not in nuevo["tipos"] and len(nuevo["tipos"]) >= MAX_TIPOS:
            continue
        nuevo["reglas"][regla] = min(MAX_VECES, nuevo["reglas"].get(regla, 0) + n)
        del_tipo = nuevo["tipos"].setdefault(tipo, {})
        del_tipo[regla] = min(MAX_VECES, del_tipo.get(regla, 0) + n)
        entro = True
    if entro:
        nuevo["aportes"] = min(MAX_VECES, nuevo["aportes"] + 1)
    return nuevo


def mas_fallan(obj, tipo, conocidas, ya=(), cuantas=CUANTAS, minimo=MINIMO):
    """Las reglas que más fallan en los diseños de todos, para un pedido: primero las de ese tipo de objeto y después las de
    cualquiera, de la que más a la que menos. Solo nombres que la app conoce (`conocidas`, en su orden), nunca una que ya va
    en el pedido (`ya`), y solo desde `minimo` veces: lo que le pasó a una sola persona una sola vez no es de todos."""
    if validar(obj):
        return []
    orden = list(conocidas)

    def de(cuentas):
        return sorted((r for r in orden if cuentas.get(r, 0) >= minimo), key=lambda r: (-cuentas[r], orden.index(r)))
    r = []
    for regla in [*de(obj["tipos"].get(tipo, {}) if isinstance(tipo, str) else {}), *de(obj["reglas"])]:
        if regla not in ya and regla not in r:
            r.append(regla)
    return r[:max(0, cuantas)]
