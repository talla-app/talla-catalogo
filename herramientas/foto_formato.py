#!/usr/bin/env python3
"""La foto de un proyecto que se publica: un JPEG chico y limpio.

Solo biblioteca estándar, y este archivo no importa nada de la app: el mismo archivo vive en `herramientas/` del repo del
catálogo (`talla-app/talla-catalogo`), que lo usa para recibir cada proyecto.

Una foto de un teléfono trae mucho más que la imagen: dónde se sacó (GPS), cuándo, con qué equipo, una miniatura, a veces un
comentario. Nada de eso se publica. La interfaz ya vuelve a dibujar la foto antes de mandarla, y con eso se pierde todo lo
demás. Aquí se revisa de nuevo y el archivo se arma otra vez con lo ÚNICO que hace falta para ver la imagen: las tablas, el
cuadro y los datos comprimidos. Cualquier otro bloque (EXIF, XMP, ICC, comentarios, lo que venga después del final) se bota,
venga de donde venga. `limpiar` no confía en quien manda la foto: lee el archivo bloque por bloque y nunca lo abre como imagen.

En el catálogo, la foto que ve la app es un JSON (tipo «fotos»): {"formato": 1, "id": "silla-de-ana", "jpeg": "<base64>"}.
Así la baja la pieza «catalogo», con su huella, y la valida este archivo antes de guardarla.
"""
import base64
import binascii
import re

FORMATO = 1
CAMPOS = ("formato", "id", "jpeg")
ID = r"[a-z0-9]+(?:-[a-z0-9]+)*"
#: La foto grande (para la página del proyecto) y la miniatura (para la galería de la app): el lado más largo, en píxeles, y
#: lo más que pesa ya limpia, en bytes. La interfaz achica la foto hasta que cabe (ui/app.js: FOTO).
FOTO = {"lado": 1600, "peso": 450 * 1024}
MINIATURA = {"lado": 640, "peso": 120 * 1024}
#: Menos que esto no es una foto de un proyecto.
LADO_MINIMO = 64
MAX_BLOQUES = 400

#: Los tres JPEG que escribe un navegador o un teléfono: corriente, extendido y progresivo, de 8 bits.
_CUADROS = (0xC0, 0xC1, 0xC2)
#: Lo que se queda además del cuadro y los datos: tablas de cuantización, tablas de Huffman e intervalo de reinicio.
_TABLAS = (0xDB, 0xC4, 0xDD)


class FotoMala(ValueError):
    """La foto no sirve. El mensaje completa la frase «la foto …» y se le puede mostrar a la persona."""


def limpiar(crudo, lado=FOTO["lado"], peso=FOTO["peso"]):
    """(jpeg limpio, ancho, alto). FotoMala si no es un JPEG corriente, si mide o pesa más de la cuenta o si está dañado."""
    if not isinstance(crudo, (bytes, bytearray)) or crudo[:2] != b"\xff\xd8":
        raise FotoMala("no es un JPEG")
    if len(crudo) > 2 * peso:
        raise FotoMala("pesa demasiado")
    crudo = bytes(crudo)
    sale, i, n = bytearray(b"\xff\xd8"), 2, len(crudo)
    bloques, cuadro, pasadas = 0, None, 0
    while True:
        if i >= n or crudo[i] != 0xFF:
            raise FotoMala("está dañada")
        while i < n and crudo[i] == 0xFF:              # un marcador puede venir con FF de relleno adelante
            i += 1
        if i >= n:
            raise FotoMala("está cortada")
        marca = crudo[i]
        i += 1
        bloques += 1
        if bloques > MAX_BLOQUES:
            raise FotoMala("trae demasiados bloques")
        if marca == 0xD9:                              # el final: lo que venga después no se copia
            if cuadro is None or not pasadas:
                raise FotoMala("no trae ninguna imagen")
            sale += b"\xff\xd9"
            break
        if marca in (0x00, 0x01, 0xD8) or 0xD0 <= marca <= 0xD7:
            raise FotoMala("está dañada")
        if i + 2 > n:
            raise FotoMala("está cortada")
        largo = int.from_bytes(crudo[i:i + 2], "big")
        if largo < 2 or i + largo > n:
            raise FotoMala("está cortada")
        cuerpo = crudo[i:i + largo]
        i += largo
        if marca in _CUADROS:
            if cuadro is not None:
                raise FotoMala("trae más de una imagen")
            if largo < 8 or cuerpo[2] != 8 or cuerpo[7] not in (1, 3) or largo != 8 + 3 * cuerpo[7]:
                raise FotoMala("no es una foto corriente de 8 bits")
            alto, ancho = int.from_bytes(cuerpo[3:5], "big"), int.from_bytes(cuerpo[5:7], "big")
            if min(ancho, alto) < LADO_MINIMO:
                raise FotoMala("es demasiado chica")
            if max(ancho, alto) > lado:
                raise FotoMala("mide demasiado")
            cuadro = (ancho, alto)
            sale += bytes((0xFF, marca)) + cuerpo
        elif marca in _TABLAS:
            sale += bytes((0xFF, marca)) + cuerpo
        elif marca == 0xDA:
            if cuadro is None:
                raise FotoMala("está dañada")
            pasadas += 1
            # Los datos comprimidos van hasta el próximo marcador de verdad. Adentro, FF 00 es un FF de los datos, FF D0…D7
            # es un reinicio y FF FF es relleno: ninguno de los tres termina los datos.
            j = i
            while True:
                j = crudo.find(b"\xff", j)
                if j < 0 or j + 1 >= n:
                    raise FotoMala("está cortada")
                sigue = crudo[j + 1]
                if sigue == 0x00 or 0xD0 <= sigue <= 0xD7:
                    j += 2
                elif sigue == 0xFF:
                    j += 1
                else:
                    break
            sale += b"\xff\xda" + cuerpo + crudo[i:j]
            i = j
        elif 0xC0 <= marca <= 0xCF:
            raise FotoMala("es un tipo de JPEG que no se publica")       # sin pérdida, jerárquico o aritmético
        # Lo demás (APP0…APP15: EXIF con el GPS, XMP, ICC, miniaturas; y los comentarios) no se copia.
    if len(sale) > peso:
        raise FotoMala("pesa demasiado")
    return bytes(sale), cuadro[0], cuadro[1]


def a_texto(jpeg):
    return base64.b64encode(jpeg).decode("ascii")


def de_texto(texto, peso=FOTO["peso"]):
    """Los bytes de una foto que llegó como base64. FotoMala si no es base64 estricto o si es más larga de lo que puede ser."""
    if not isinstance(texto, str) or len(texto) > 4 * (2 * peso) // 3 + 8:
        raise FotoMala("pesa demasiado")
    try:
        return base64.b64decode(texto.encode("ascii"), validate=True)
    except (binascii.Error, UnicodeEncodeError, ValueError):
        raise FotoMala("no se pudo leer") from None


def validar(obj):
    """Los problemas de una foto del catálogo ([] si sirve): {formato, id, jpeg}. Sin «jpeg» también vale: así es la entrada
    del índice, que no trae la imagen. Con «jpeg», tiene que ser una miniatura YA limpia: si al limpiarla cambia un solo byte,
    traía algo de más y no entra."""
    if not isinstance(obj, dict):
        return ["no es un objeto"]
    p = [f"campo desconocido: {str(k)[:30]}" for k in obj if k not in CAMPOS]
    if obj.get("formato", FORMATO) != FORMATO or isinstance(obj.get("formato"), bool):
        p.append("formato desconocido")
    if not isinstance(obj.get("id"), str) or not re.fullmatch(ID, obj["id"]) or len(obj["id"]) > 60:
        p.append("id raro")
    if "jpeg" in obj:
        try:
            crudo = de_texto(obj["jpeg"], MINIATURA["peso"])
            if limpiar(crudo, MINIATURA["lado"], MINIATURA["peso"])[0] != crudo:
                p.append("la foto trae datos de más")
        except FotoMala as e:
            p.append(f"la foto {e}")
    return p
