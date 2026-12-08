#!/usr/bin/env python3
"""El paquete de un proyecto que se publica: un .zip con la receta, la foto y su miniatura.

Solo biblioteca estándar. El mismo archivo vive en `herramientas/` del repo del catálogo: la app lo escribe (`armar`) y el
catálogo lo lee (`leer`), con las mismas reglas. `leer` no confía en quien manda el paquete:

- trae exactamente tres archivos, con estos nombres, sin carpetas, sin repetidos y sin cifrar;
- cada uno tiene su tope de peso, y se lee solo hasta ese tope (un zip puede mentir sobre lo que pesa por dentro);
- la receta pasa `receta_formato.validar` entera y es del formato de hoy;
- cada foto se vuelve a armar con `foto_formato.limpiar`: del archivo que llegó no se copia nada que no sea la imagen.

Nunca se extrae nada al disco: todo se lee en memoria.
"""
import io
import json
import zipfile

import foto_formato
import receta_formato

RECETA, FOTO, MINIATURA = "receta.json", "foto.jpg", "miniatura.jpg"
NOMBRES = (RECETA, FOTO, MINIATURA)
#: Lo más que pesa la receta, y el paquete entero (las dos fotos, la receta y lo que agrega el zip).
MAX_RECETA = 400 * 1024
MAX_PAQUETE = MAX_RECETA + foto_formato.FOTO["peso"] + foto_formato.MINIATURA["peso"] + 16 * 1024
#: Cómo se llama el paquete de un proyecto: «<id>-talla.zip».
SUFIJO = "-talla.zip"


class PaqueteMalo(ValueError):
    """El paquete no sirve. El mensaje se le puede mostrar a la persona."""


def receta_limpia(receta):
    """La receta como se publica: sin «autor» (lo pone el catálogo, con la cuenta de quien la envía) y validada."""
    if not isinstance(receta, dict):
        raise PaqueteMalo("el proyecto no es una receta")
    r = {k: v for k, v in receta.items() if k != "autor"}
    if r.get("formato") != receta_formato.FORMATO:
        raise PaqueteMalo("el proyecto está en un formato anterior: ábrelo y guárdalo de nuevo en Talla")
    problemas = receta_formato.validar(r)
    if problemas:
        raise PaqueteMalo("el proyecto no pasa el formato: " + ", ".join(map(str, problemas[:5])))
    return r


def _fotos(foto, miniatura):
    try:
        grande = foto_formato.limpiar(foto, foto_formato.FOTO["lado"], foto_formato.FOTO["peso"])[0]
    except foto_formato.FotoMala as e:
        raise PaqueteMalo(f"la foto {e}") from None
    try:
        chica = foto_formato.limpiar(miniatura, foto_formato.MINIATURA["lado"], foto_formato.MINIATURA["peso"])[0]
    except foto_formato.FotoMala as e:
        raise PaqueteMalo(f"la miniatura {e}") from None
    return grande, chica


def armar(receta, foto, miniatura):
    """Los bytes del .zip. Las fotos se limpian aquí, y la receta va sin «autor». Siempre sale igual con lo mismo adentro:
    los archivos no llevan la hora en que se hizo el paquete."""
    r = receta_limpia(receta)
    grande, chica = _fotos(foto, miniatura)
    texto = json.dumps(r, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(texto) > MAX_RECETA:
        raise PaqueteMalo("el proyecto pesa demasiado")
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, datos in ((RECETA, texto), (FOTO, grande), (MINIATURA, chica)):
            z.writestr(zipfile.ZipInfo(nombre, date_time=(1980, 1, 1, 0, 0, 0)), datos, zipfile.ZIP_DEFLATED)
    return salida.getvalue()


def leer(crudo):
    """{"receta": …, "foto": bytes, "miniatura": bytes} de un paquete. PaqueteMalo si algo no calza."""
    if not isinstance(crudo, (bytes, bytearray)) or len(crudo) > MAX_PAQUETE:
        raise PaqueteMalo("el paquete pesa demasiado")
    try:
        z = zipfile.ZipFile(io.BytesIO(bytes(crudo)))
    except (zipfile.BadZipFile, OSError, ValueError):
        raise PaqueteMalo("el paquete no es un .zip de Talla") from None
    topes = {RECETA: MAX_RECETA, FOTO: 2 * foto_formato.FOTO["peso"], MINIATURA: 2 * foto_formato.MINIATURA["peso"]}
    partes = {}
    with z:
        dentro = z.infolist()
        if len(dentro) != len(NOMBRES) or sorted(x.filename for x in dentro) != sorted(NOMBRES):
            raise PaqueteMalo("el paquete no trae lo que tiene que traer")
        for info in dentro:
            if info.flag_bits & 0x1 or info.is_dir() or info.file_size > topes[info.filename]:
                raise PaqueteMalo("el paquete trae un archivo que no se puede leer")
            try:
                with z.open(info) as f:
                    datos = f.read(topes[info.filename] + 1)
            except (zipfile.BadZipFile, OSError, ValueError, RuntimeError, NotImplementedError, EOFError):
                raise PaqueteMalo("el paquete está dañado") from None
            if len(datos) > topes[info.filename]:
                raise PaqueteMalo("el paquete trae un archivo que pesa demasiado")
            partes[info.filename] = datos
    try:
        receta = json.loads(partes[RECETA].decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise PaqueteMalo("la receta del paquete no se entiende") from None
    receta = receta_limpia(receta)
    grande, chica = _fotos(partes[FOTO], partes[MINIATURA])
    return {"receta": receta, "foto": grande, "miniatura": chica}
