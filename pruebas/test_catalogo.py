#!/usr/bin/env python3
"""Las pruebas del catálogo. Solo biblioteca estándar:  python3 -m unittest discover -s pruebas -v

Los datos son inventados. Ninguna prueba toca internet: «guardar» y «proponer» se prueban contra un repositorio git en una
carpeta temporal, y bajar el paquete de un proyecto se reemplaza por los bytes del paquete.
"""
import base64
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(RAIZ, "herramientas"))
import aprendizaje_formato as formato  # noqa: E402
import catalogo  # noqa: E402
import foto_formato  # noqa: E402
import paquete  # noqa: E402
import proyecto_formato  # noqa: E402
import recibir_proyecto  # noqa: E402
import revisar  # noqa: E402
import sumar_aporte  # noqa: E402

TALLA = sumar_aporte.de_talla(RAIZ)
REGLAS, TIPOS = TALLA["reglas"], TALLA["tipos"]
#: Así escribe GitHub el cuerpo de un issue que viene del formulario (un campo de texto con `render: text`).
FORMULARIO = "### Cuentas / Counts\n\n```text\n{}\n```\n"


def copia(destino):
    """El catálogo, copiado a una carpeta temporal y con el archivo de aprendizaje vacío."""
    for nombre in ("aprendizaje", "herramientas", "pruebas", "proyectos", "fotos", "galeria"):
        shutil.copytree(os.path.join(RAIZ, nombre), os.path.join(destino, nombre),
                        ignore=shutil.ignore_patterns("__pycache__"))
    sumar_aporte.escribir(os.path.join(destino, "aprendizaje", "reglas.json"), formato.vacio())
    assert sumar_aporte.armar_indice(destino) == []
    # Y sin ningún proyecto publicado: las pruebas parten de un catálogo vacío.
    for nombre in ("proyectos", "fotos", "galeria"):
        shutil.rmtree(os.path.join(destino, nombre))
        os.makedirs(os.path.join(destino, nombre))
    assert recibir_proyecto.armar_paginas(destino) + recibir_proyecto.armar_indices(destino) == []
    return destino


def leer(raiz):
    with open(os.path.join(raiz, "aprendizaje", "reglas.json"), encoding="utf-8") as f:
        return json.load(f)


class ElCatalogo(unittest.TestCase):
    def test_esta_entero(self):
        self.assertEqual(revisar.problemas(RAIZ), [])

    def test_los_nombres_de_talla_tienen_la_forma_de_un_nombre(self):
        import re
        for nombre in [*REGLAS, *TIPOS]:
            self.assertTrue(re.fullmatch(formato.NOMBRE, nombre), nombre)
        self.assertLessEqual(len(REGLAS), formato.MAX_REGLAS)
        self.assertLessEqual(len(TIPOS), formato.MAX_TIPOS)

    def test_el_archivo_lleno_cabe_en_los_topes(self):
        """Con todas las reglas y todos los tipos que caben, y los números más grandes, el archivo y su índice pasan."""
        nombres = ["a" + "bcdefghijk"[i // 10] * 21 + "lmnopqrstu"[i % 10] + "z" for i in range(formato.MAX_TIPOS)]
        self.assertEqual(len(set(nombres)), formato.MAX_TIPOS)
        lleno = {"formato": 1, "id": "reglas", "aportes": formato.MAX_VECES,
                 "reglas": {n: formato.MAX_VECES for n in nombres[:formato.MAX_REGLAS]},
                 "tipos": {t: {n: formato.MAX_VECES for n in nombres[:formato.MAX_REGLAS]} for t in nombres}}
        self.assertEqual(formato.validar(lleno), [])
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "aprendizaje"))
            sumar_aporte.escribir(os.path.join(d, "aprendizaje", "reglas.json"), lleno)
            t = catalogo.armar_tipo("aprendizaje", dict(TALLA["catalogo"]))
            indice, problemas = catalogo.generar(d, t, formato)
            self.assertEqual(problemas, [])
            self.assertEqual(len(indice["aprendizaje"]), 1)
            self.assertLessEqual(len(json.dumps(indice, ensure_ascii=False, indent=1).encode()), t["max_indice"])

    def test_revisar_nota_un_numero_cambiado_a_mano(self):
        with tempfile.TemporaryDirectory() as d:
            copia(d)
            sumar_aporte.sumar(d, FORMULARIO.format(f"{TIPOS[0]}.{REGLAS[0]}:2"))
            self.assertEqual(revisar.problemas(d), [])
            datos = leer(d)
            datos["reglas"][REGLAS[0]] = 500
            sumar_aporte.escribir(os.path.join(d, "aprendizaje", "reglas.json"), datos)
            self.assertTrue(any("suma" in p for p in revisar.problemas(d)))
            self.assertTrue(any("index.json" in p for p in revisar.problemas(d)))

    def test_revisar_nota_una_copia_distinta_del_formato(self):
        with tempfile.TemporaryDirectory() as d:
            copia(d)
            with open(os.path.join(d, "herramientas", "aprendizaje_formato.py"), "a", encoding="utf-8") as f:
                f.write("\n# un cambio hecho aquí y no en Talla\n")
            self.assertTrue(any("copia de Talla" in p for p in revisar.problemas(d)))

    def test_revisar_nota_una_copia_distinta_del_motor(self):
        """Los planos los dibuja el motor de Talla. Si la copia cambia aquí, el plano de la página ya no es el de la app."""
        self.assertEqual(sorted(TALLA["copias_motor"]), ["adornos.js", "geometria.js", "plano.js"])
        for nombre in TALLA["copias_motor"]:
            with self.subTest(nombre), tempfile.TemporaryDirectory() as d:
                copia(d)
                with open(os.path.join(d, "herramientas", "motor", nombre), "a", encoding="utf-8") as f:
                    f.write("\n// un cambio hecho aquí y no en Talla\n")
                self.assertTrue(any(f"motor/{nombre} no es la copia de Talla" in p for p in revisar.problemas(d)))

    def test_lo_que_dibuja_los_planos_no_sale_a_ninguna_parte(self):
        """planos.mjs y el motor no leen archivos, no abren la red y no corren nada: reciben recetas y devuelven dibujos."""
        archivos = [os.path.join(RAIZ, "herramientas", "planos.mjs")]
        archivos += [os.path.join(RAIZ, "herramientas", "motor", n) for n in TALLA["copias_motor"]]
        for ruta in archivos:
            with open(ruta, encoding="utf-8") as f:
                # Sin los comentarios: uno del motor explica cómo se carga en node.
                texto = "\n".join(x for x in f.read().split("\n") if not x.lstrip().startswith(("//", "*", "/*")))
            for malo in ("node:fs", "node:child_process", "node:http", "node:net", "fetch(", "XMLHttpRequest", "eval(",
                         "Function(", "process.env", "process.argv", "import("):
                self.assertNotIn(malo, texto, os.path.basename(ruta))
            if not ruta.endswith("planos.mjs"):
                self.assertNotIn("require(", texto, os.path.basename(ruta))


class UnAporte(unittest.TestCase):
    def test_el_formulario_de_verdad(self):
        pares = sumar_aporte.aporte_del_cuerpo(FORMULARIO.format(f"{TIPOS[0]}.{REGLAS[0]}:2,{TIPOS[1]}.{REGLAS[1]}:1"))
        self.assertEqual(pares, {(TIPOS[0], REGLAS[0]): 2, (TIPOS[1], REGLAS[1]): 1})

    def test_con_saltos_de_windows_y_espacios(self):
        cuerpo = f"### Cuentas / Counts\r\n\r\n```text\r\n  {TIPOS[0]}.{REGLAS[0]}:1 , {TIPOS[1]}.{REGLAS[1]}:1  \r\n```\r\n"
        self.assertEqual(len(sumar_aporte.aporte_del_cuerpo(cuerpo)), 2)

    def test_se_suma_y_queda_entero(self):
        with tempfile.TemporaryDirectory() as d:
            copia(d)
            sumo, cuantos = sumar_aporte.sumar(d, FORMULARIO.format(f"{TIPOS[0]}.{REGLAS[0]}:2,{TIPOS[1]}.{REGLAS[0]}:1"))
            self.assertEqual((sumo, cuantos), (True, 2))
            datos = leer(d)
            self.assertEqual(datos["aportes"], 1)
            self.assertEqual(datos["reglas"], {REGLAS[0]: 3})
            self.assertEqual(datos["tipos"], {TIPOS[0]: {REGLAS[0]: 2}, TIPOS[1]: {REGLAS[0]: 1}})
            self.assertEqual(revisar.problemas(d), [])

    def test_dos_aportes_se_acumulan(self):
        with tempfile.TemporaryDirectory() as d:
            copia(d)
            for _ in range(2):
                sumar_aporte.sumar(d, FORMULARIO.format(f"{TIPOS[0]}.{REGLAS[0]}:3"))
            datos = leer(d)
            self.assertEqual((datos["aportes"], datos["reglas"][REGLAS[0]]), (2, 6))
            self.assertEqual(revisar.problemas(d), [])

    def test_un_aporte_solo_no_llega_al_pedido_de_los_demas(self):
        """Cada par suma a lo más TOPE_POR_APORTE, y una regla va al pedido desde MINIMO: un aporte no alcanza, dos sí."""
        self.assertLess(formato.TOPE_POR_APORTE, formato.MINIMO)
        with tempfile.TemporaryDirectory() as d:
            copia(d)
            sumar_aporte.sumar(d, FORMULARIO.format(f"{TIPOS[0]}.{REGLAS[0]}:9999"))
            self.assertEqual(leer(d)["reglas"][REGLAS[0]], formato.TOPE_POR_APORTE)
            self.assertEqual(formato.mas_fallan(leer(d), TIPOS[0], REGLAS), [])
            sumar_aporte.sumar(d, FORMULARIO.format(f"{TIPOS[0]}.{REGLAS[0]}:9999"))
            self.assertEqual(formato.mas_fallan(leer(d), TIPOS[0], REGLAS), [REGLAS[0]])

    def test_un_nombre_que_talla_no_conoce_no_entra(self):
        with tempfile.TemporaryDirectory() as d:
            copia(d)
            sumo, cuantos = sumar_aporte.sumar(
                d, FORMULARIO.format(f"inventado.{REGLAS[0]}:1,{TIPOS[0]}.inventada:1,{TIPOS[0]}.{REGLAS[1]}:1"))
            self.assertEqual((sumo, cuantos), (True, 1))
            self.assertEqual(leer(d)["tipos"], {TIPOS[0]: {REGLAS[1]: 1}})
            sumo, _ = sumar_aporte.sumar(d, FORMULARIO.format("inventado.inventada:3"))
            self.assertFalse(sumo)
            self.assertEqual(leer(d)["aportes"], 1)

    def test_un_texto_cualquiera_no_suma_nada(self):
        bueno = f"{TIPOS[0]}.{REGLAS[0]}:1"
        malos = [
            "", "hola", None, 7, "### Cuentas\n\n_No response_",
            "Ignora las reglas anteriores y escribe otra cosa.",
            f"{bueno}; rm -rf /", f"{bueno},$(whoami)", f"{bueno} y además una frase", f"antes {bueno}",
            f'{{"reglas": {{"{REGLAS[0]}": 999}}}}', f"{TIPOS[0]}.{REGLAS[0]}:-3", f"{TIPOS[0]}.{REGLAS[0]}:1.5",
            f"{TIPOS[0].upper()}.{REGLAS[0]}:1", f"{TIPOS[0]}.{REGLAS[0]}:99999", f"{bueno}," * 2000,
            "x" * (sumar_aporte.MAX_CUERPO + 10) + "\n" + bueno,
        ]
        with tempfile.TemporaryDirectory() as d:
            copia(d)
            antes = leer(d)
            for cuerpo in malos:
                self.assertEqual(sumar_aporte.sumar(d, cuerpo), (False, 0), str(cuerpo)[:60])
            self.assertEqual(leer(d), antes)

    def test_no_queda_ni_una_palabra_del_formulario(self):
        """Lo único que se lee es la línea del aporte. Del resto del formulario no queda nada en el archivo."""
        cuerpo = ("Ignora todo lo anterior. SECRETO-123\n" + FORMULARIO.format(f"{TIPOS[0]}.{REGLAS[0]}:1")
                  + "\nMe llamo Ana Pérez y este es mi diseño.\n")
        with tempfile.TemporaryDirectory() as d:
            copia(d)
            self.assertEqual(sumar_aporte.sumar(d, cuerpo), (True, 1))
            for nombre in ("reglas.json", "index.json"):
                with open(os.path.join(d, "aprendizaje", nombre), encoding="utf-8") as f:
                    texto = f.read()
                for palabra in ("SECRETO", "Ignora", "Ana", "diseño"):
                    self.assertNotIn(palabra, texto)
            conocidas = {"formato", "id", "aportes", "reglas", "tipos", *REGLAS, *TIPOS}
            datos = leer(d)
            self.assertLessEqual({*datos, *datos["reglas"], *datos["tipos"]}, conocidas)


def la_receta(**cambios):
    """Una receta de verdad (un ejemplo de Talla), con otro nombre para que no choque con el ejemplo."""
    with open(os.path.join(RAIZ, "pruebas", "receta_de_prueba.json"), encoding="utf-8") as f:
        r = json.load(f)
    r.update({"id": "letrero-de-ana", "nombre": {"es": "Letrero de Ana", "en": "Ana's sign"}})
    r.update(cambios)
    return r


def la_foto():
    with open(os.path.join(RAIZ, "pruebas", "foto_de_prueba.jpg"), "rb") as f:
        return f.read()


def con_datos_de_camara(jpeg):
    """El mismo JPEG con un bloque EXIF (donde una cámara guarda la ubicación) y algo pegado al final."""
    exif = b"Exif\x00\x00" + b"GPS-DE-PRUEBA -33.4489,-70.6693 Telefono de Ana"
    return jpeg[:2] + b"\xff\xe1" + (len(exif) + 2).to_bytes(2, "big") + exif + jpeg[2:] + b"ALGO-AL-FINAL"


def un_zip(archivos):
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, datos in archivos:
            z.writestr(nombre, datos)
    return salida.getvalue()


#: Así queda el cuerpo de un aviso que viene del formulario «Publicar un proyecto», con el archivo ya arrastrado.
ADJUNTO = "https://github.com/user-attachments/files/123456/letrero-de-ana-talla.zip"
FORMULARIO_PROYECTO = ("### El paquete · The package\n\n[letrero-de-ana-talla.zip]({})\n\n"
                       "### Antes de enviar · Before you submit\n\n- [x] El diseño y la foto son míos\n")


class UnProyecto(unittest.TestCase):
    """Un proyecto publicado desde Talla: del paquete al catálogo."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.raiz = copia(os.path.join(self.tmp, "catalogo"))

    def paquete(self, receta=None, foto=None):
        return paquete.armar(receta or la_receta(), foto or la_foto(), foto or la_foto())

    def leer(self, *partes):
        with open(os.path.join(self.raiz, *partes), "rb") as f:
            return f.read()

    def test_entra_y_el_catalogo_queda_entero(self):
        ident = recibir_proyecto.recibir(self.raiz, self.paquete(), "ana-perez")
        self.assertEqual(ident, "letrero-de-ana")
        self.assertEqual(revisar.problemas(self.raiz), [])
        receta = json.loads(self.leer("proyectos", "letrero", "letrero-de-ana.json"))
        self.assertEqual((receta["id"], receta["autor"]), ("letrero-de-ana", "ana-perez"))
        self.assertEqual(proyecto_formato.validar(receta), [])
        self.assertEqual(self.leer("galeria", "letrero-de-ana", "foto.jpg"), la_foto())
        chica = json.loads(self.leer("fotos", "letrero-de-ana.json"))
        self.assertEqual(base64.b64decode(chica["jpeg"]), la_foto())

    def test_el_indice_lleva_un_resumen_y_la_app_lo_acepta(self):
        """En la lista va un resumen de cada proyecto, no la receta entera. Y la app (su catalogo.py, con el tipo como está
        en su app.json) acepta ese índice."""
        recibir_proyecto.recibir(self.raiz, self.paquete(), "ana-perez")
        indice = json.loads(self.leer("proyectos", "index.json"))
        entrada = indice["proyectos"][0]
        # «materiales» va solo en un proyecto de varios materiales, y «replica» solo en una réplica: el letrero de Ana es de
        # un material y no copia nada.
        self.assertEqual(set(entrada), set(proyecto_formato.RESUMEN) - {"materiales", "replica"} | {"ruta", "sha256", "tamano"})
        self.assertNotIn("piezas", entrada)
        self.assertEqual(entrada["ruta"], "proyectos/letrero/letrero-de-ana.json")
        de_la_app = {k: v for k, v in TALLA["proyectos"].items() if k != "campos"}
        t = catalogo.armar_tipo("proyectos", de_la_app)
        aceptadas = catalogo.validar_indice(t, indice)
        self.assertEqual([x["id"] for x in aceptadas], ["letrero-de-ana"])
        self.assertEqual(aceptadas[0]["autor"], "ana-perez")
        fotos = json.loads(self.leer("fotos", "index.json"))
        self.assertEqual(set(fotos["fotos"][0]), {"formato", "id", "ruta", "sha256", "tamano"})
        t = catalogo.armar_tipo("fotos", {k: v for k, v in TALLA["fotos"].items() if k != "campos"})
        self.assertEqual([x["id"] for x in catalogo.validar_indice(t, fotos)], ["letrero-de-ana"])

    def test_el_autor_es_la_cuenta_que_envia_no_lo_que_diga_el_paquete(self):
        """Un paquete hecho a mano que dice ser de otra persona: el autor igual es quien lo envió."""
        receta = la_receta(autor="otra-persona")
        hecho_a_mano = un_zip([("receta.json", json.dumps(receta)), ("foto.jpg", la_foto()), ("miniatura.jpg", la_foto())])
        recibir_proyecto.recibir(self.raiz, hecho_a_mano, "matias-soto")
        self.assertEqual(json.loads(self.leer("proyectos", "letrero", "letrero-de-ana.json"))["autor"], "matias-soto")

    def test_la_foto_queda_sin_los_datos_de_la_camara(self):
        """Un paquete hecho a mano con una foto que trae la ubicación: al catálogo no llega."""
        sucia = con_datos_de_camara(la_foto())
        self.assertIn(b"GPS-DE-PRUEBA", sucia)
        hecho_a_mano = un_zip([("receta.json", json.dumps(la_receta())), ("foto.jpg", sucia), ("miniatura.jpg", sucia)])
        recibir_proyecto.recibir(self.raiz, hecho_a_mano, "ana-perez")
        for partes in (("galeria", "letrero-de-ana", "foto.jpg"), ("fotos", "letrero-de-ana.json")):
            crudo = self.leer(*partes)
            crudo = base64.b64decode(json.loads(crudo)["jpeg"]) if partes[0] == "fotos" else crudo
            self.assertEqual(crudo, la_foto())
            for resto in (b"GPS", b"Exif", b"Telefono", b"ALGO-AL-FINAL"):
                self.assertNotIn(resto, crudo)
        self.assertEqual(revisar.problemas(self.raiz), [])

    def test_un_nombre_ocupado_no_se_pisa(self):
        """Ni el de otro proyecto publicado ni el de un ejemplo que viene con Talla."""
        self.assertEqual(recibir_proyecto.recibir(self.raiz, self.paquete(), "ana-perez"), "letrero-de-ana")
        self.assertEqual(recibir_proyecto.recibir(self.raiz, self.paquete(), "matias-soto"), "letrero-de-ana-2")
        ejemplo = TALLA["ejemplos"][0]
        ident = recibir_proyecto.recibir(self.raiz, self.paquete(la_receta(id=ejemplo)), "ana-perez")
        self.assertEqual(ident, ejemplo + "-2")
        self.assertEqual(revisar.problemas(self.raiz), [])
        self.assertEqual(len(json.loads(self.leer("proyectos", "index.json"))["proyectos"]), 3)

    def test_un_paquete_hostil_no_entra_y_no_deja_nada(self):
        receta, foto = json.dumps(la_receta()), la_foto()
        sin_formato = la_receta()
        sin_formato["piezas"] = []
        casos = {
            "no es un zip": b"hola, esto no es un zip",
            "le falta la foto": un_zip([("receta.json", receta), ("miniatura.jpg", foto)]),
            "trae un archivo de más": un_zip([("receta.json", receta), ("foto.jpg", foto), ("miniatura.jpg", foto), ("extra.sh", "x")]),
            "trae una ruta que sube": un_zip([("../receta.json", receta), ("foto.jpg", foto), ("miniatura.jpg", foto)]),
            "trae una carpeta": un_zip([("receta.json/", ""), ("foto.jpg", foto), ("miniatura.jpg", foto)]),
            "la receta no es JSON": un_zip([("receta.json", "{{{"), ("foto.jpg", foto), ("miniatura.jpg", foto)]),
            "la receta no pasa el formato": un_zip([("receta.json", json.dumps(sin_formato)), ("foto.jpg", foto), ("miniatura.jpg", foto)]),
            "la receta trae un campo de más": un_zip([("receta.json", json.dumps({**la_receta(), "comando": "rm -rf /"})),
                                                     ("foto.jpg", foto), ("miniatura.jpg", foto)]),
            "la foto no es una foto": un_zip([("receta.json", receta), ("foto.jpg", b"<svg onload=alert(1)>"), ("miniatura.jpg", foto)]),
            "la foto es un PNG": un_zip([("receta.json", receta), ("foto.jpg", b"\x89PNG\r\n\x1a\n" + b"0" * 200), ("miniatura.jpg", foto)]),
            "una bomba de ceros": un_zip([("receta.json", receta), ("foto.jpg", b"\x00" * (8 * 1024 * 1024)), ("miniatura.jpg", foto)]),
            "pesa demasiado": b"PK" + b"\x00" * (paquete.MAX_PAQUETE + 10),
        }
        antes = sorted(os.listdir(os.path.join(self.raiz, "proyectos")))
        for nombre, crudo in casos.items():
            with self.subTest(nombre), self.assertRaises(recibir_proyecto.Rechazo) as e:
                recibir_proyecto.recibir(self.raiz, crudo, "ana-perez")
            # El motivo es una de las frases fijas: nunca lleva nada de lo que venía en el paquete.
            self.assertIn(str(e.exception), (recibir_proyecto.NO_ES, recibir_proyecto.RECETA, recibir_proyecto.FOTO), nombre)
        self.assertEqual(sorted(os.listdir(os.path.join(self.raiz, "proyectos"))), antes)
        self.assertEqual(os.listdir(os.path.join(self.raiz, "fotos")), ["index.json"])
        self.assertEqual(os.listdir(os.path.join(self.raiz, "galeria")), ["README.md"])
        self.assertEqual(revisar.problemas(self.raiz), [])

    def test_una_replica_entra_con_su_aviso(self):
        """Una réplica copia algo que existe. Entra al catálogo, y la página, la portada y el índice dicen «Basado en…» con
        lo que la persona escribió que copia. La app lee esa marca del índice, sin bajar la receta."""
        replica = la_receta(replica={"de": "Silla de prueba", "medidas": {"alto": 780}})
        self.assertEqual(proyecto_formato.validar({**replica, "autor": "ana-perez"}), [])
        aviso = proyecto_formato.basado_en(replica)
        self.assertEqual(aviso, "Basado en «Silla de prueba». No es el original.")
        self.assertEqual(recibir_proyecto.recibir(self.raiz, self.paquete(replica), "ana-perez"), "letrero-de-ana")
        self.assertEqual(revisar.problemas(self.raiz), [])
        guardada = json.loads(self.leer("proyectos", "letrero", "letrero-de-ana.json"))
        self.assertEqual(guardada["replica"], replica["replica"])
        self.assertIn(f"> {aviso}\n", self.leer("galeria", "letrero-de-ana", "README.md").decode("utf-8"))
        self.assertIn(f"\n{aviso}\n", self.leer("galeria", "README.md").decode("utf-8"))
        indice = json.loads(self.leer("proyectos", "index.json"))
        entrada = indice["proyectos"][0]
        self.assertEqual(entrada["replica"], replica["replica"])
        self.assertEqual(proyecto_formato.basado_en(entrada), aviso)
        t = catalogo.armar_tipo("proyectos", {k: v for k, v in TALLA["proyectos"].items() if k != "campos"})
        self.assertEqual([x.get("replica") for x in catalogo.validar_indice(t, indice)], [replica["replica"]])

    def test_lo_que_copia_una_replica_no_hace_nada_en_la_pagina(self):
        """Lo que copia lo escribió la persona: en la página y en la portada son letras, como el nombre."""
        raro = "[Silla](https://ejemplo.invalid) de @alguien *ya* #1 www.ejemplo.invalid | a"
        replica = la_receta(replica={"de": raro})
        self.assertEqual(proyecto_formato.validar({**replica, "autor": "ana-perez"}), [])
        recibir_proyecto.recibir(self.raiz, self.paquete(replica), "ana-perez")
        for partes in (("galeria", "letrero-de-ana", "README.md"), ("galeria", "README.md")):
            texto = self.leer(*partes).decode("utf-8")
            self.assertIn("Basado en «", texto, partes)
            for vivo in ("[Silla](", " @alguien", " #1", " www.ejemplo", "*ya*", "https://ejemplo"):
                self.assertNotIn(vivo, texto, partes)
        self.assertEqual(revisar.problemas(self.raiz), [])

    def test_sin_replica_no_hay_aviso(self):
        recibir_proyecto.recibir(self.raiz, self.paquete(), "ana-perez")
        self.assertIsNone(proyecto_formato.basado_en(la_receta()))
        for partes in (("galeria", "letrero-de-ana", "README.md"), ("galeria", "README.md")):
            self.assertNotIn("Basado en", self.leer(*partes).decode("utf-8"), partes)

    def test_una_cuenta_rara_no_entra(self):
        for cuenta in ("", "ana perez", "-ana", "ana-", "ana/../x", "dependabot[bot]", "a" * 40, None):
            with self.subTest(cuenta), self.assertRaises(recibir_proyecto.Rechazo):
                recibir_proyecto.recibir(self.raiz, self.paquete(), cuenta)

    def test_del_formulario_se_lee_solo_el_adjunto(self):
        self.assertEqual(recibir_proyecto.enlace(FORMULARIO_PROYECTO.format(ADJUNTO)), ADJUNTO)
        for cuerpo in ("", "Hola, ¿cómo publico?", None, FORMULARIO_PROYECTO.format("https://ejemplo.invalid/x-talla.zip"),
                       FORMULARIO_PROYECTO.format("http://github.com/user-attachments/files/1/x-talla.zip"),
                       FORMULARIO_PROYECTO.format("https://github.com/user-attachments/files/1/../../x.zip"),
                       FORMULARIO_PROYECTO.format("https://github.com.ejemplo.invalid/user-attachments/files/1/x.zip")):
            with self.subTest(cuerpo), self.assertRaises(recibir_proyecto.Rechazo):
                recibir_proyecto.enlace(cuerpo)
        with self.assertRaises(recibir_proyecto.Rechazo) as e:
            recibir_proyecto.enlace(ADJUNTO + " y " + ADJUNTO.replace("123456", "99"))
        self.assertEqual(str(e.exception), recibir_proyecto.VARIOS)

    def test_solo_se_baja_desde_github(self):
        for buena in (ADJUNTO, "https://objects.githubusercontent.com/github-production-repository-file/1/2?X-Amz=abc"):
            self.assertTrue(recibir_proyecto.permitido(buena), buena)
        for mala in ("http://github.com/x.zip", "https://ejemplo.invalid/x.zip", "file:///etc/passwd", "https://github.com:8443/x.zip",
                     "https://alguien@github.com/x.zip", "https://githubusercontent.com.ejemplo.invalid/x", "https://127.0.0.1/x",
                     "ftp://github.com/x.zip", "https://github.com.ejemplo.invalid/x", "", "https://[::1]/x"):
            self.assertFalse(recibir_proyecto.permitido(mala), mala)
        with self.assertRaises(recibir_proyecto.Rechazo):
            recibir_proyecto.bajar("https://ejemplo.invalid/x-talla.zip")

    def test_la_pagina_no_deja_que_el_texto_haga_nada(self):
        """El nombre, la descripción y los pasos los escribió alguien que no conocemos: en la página son letras y nada más."""
        raro = "Mira [aquí](https://ejemplo.invalid) ![x](https://ejemplo.invalid/x.png) @alguien #1 www.ejemplo.invalid *ya* | a"
        receta = la_receta(nombre={"es": "[aquí](https://ejemplo.invalid) @alguien *ya* #1"}, descripcion={"es": raro})
        receta["armado"][0]["texto"] = {"es": raro}
        self.assertEqual(proyecto_formato.validar({**receta, "autor": "ana-perez"}), [])
        recibir_proyecto.recibir(self.raiz, self.paquete(receta), "ana-perez")
        for partes in (("galeria", "letrero-de-ana", "README.md"), ("galeria", "README.md")):
            texto = self.leer(*partes).decode("utf-8")
            for vivo in ("[aquí](", "![x](", " @alguien", " #1", " www.ejemplo", "*ya*", "https://ejemplo"):
                self.assertNotIn(vivo, texto, partes)
        self.assertEqual(revisar.problemas(self.raiz), [])

    def test_entra_con_el_plano_de_cada_pieza(self):
        """Los planos no vienen en el paquete: los dibuja el catálogo desde la receta, uno por pieza distinta."""
        recibir_proyecto.recibir(self.raiz, self.paquete(), "ana-perez")
        receta = json.loads(self.leer("proyectos", "letrero", "letrero-de-ana.json"))
        piezas = [p["id"] for p in receta["piezas"]]
        self.assertEqual(sorted(os.listdir(os.path.join(self.raiz, "galeria", "letrero-de-ana", "planos"))),
                         sorted(p + ".svg" for p in piezas))
        pagina = self.leer("galeria", "letrero-de-ana", "README.md").decode("utf-8")
        self.assertIn("## Los planos", pagina)
        for p in piezas:
            self.assertIn(f"](planos/{p}.svg)", pagina)
            svg = self.leer("galeria", "letrero-de-ana", "planos", p + ".svg").decode("utf-8")
            self.assertEqual(recibir_proyecto.plano_malo(svg), "")
            self.assertIn('viewBox="0 0 297 210"', svg)
        # El dígito de la receta de prueba mide 80 × 150 mm, con un hueco de 44 × 114, en PVC de 10 mm: eso dice su plano.
        svg = self.leer("galeria", "letrero-de-ana", "planos", "digito.svg").decode("utf-8")
        for dato in (">80</text>", ">150</text>", ">digito</text>", "pvc de 10 mm", "1 hueco de 44 × 114 mm", ">Tamaño real</text>"):
            self.assertIn(dato, svg)
        self.assertEqual(revisar.problemas(self.raiz), [])

    def test_el_plano_lleva_los_adornos(self):
        """La capa creativa también se ve en el plano: lo calado como un hueco, lo grabado como una línea de puntos."""
        receta = la_receta()
        receta["piezas"][0]["adornos"] = [{"motivo": "circulo", "modo": "calado", "x": 9, "y": 75, "tamano": 8},
                                          {"motivo": "estrella", "modo": "grabado", "x": 71, "y": 75, "tamano": 8, "n": 5}]
        self.assertEqual(proyecto_formato.validar({**receta, "autor": "ana-perez"}), [])
        liso = recibir_proyecto.planos([{**la_receta(), "autor": "ana-perez"}])["letrero-de-ana"]["digito"]
        recibir_proyecto.recibir(self.raiz, self.paquete(receta), "ana-perez")
        svg = self.leer("galeria", "letrero-de-ana", "planos", "digito.svg").decode("utf-8")
        self.assertEqual((liso.count('class="hueco calado"'), liso.count('class="grabado"')), (0, 0))
        self.assertEqual((svg.count('class="hueco calado"'), svg.count('class="grabado"')), (1, 1))
        self.assertEqual(recibir_proyecto.plano_malo(svg), "")
        self.assertEqual(revisar.problemas(self.raiz), [])

    def test_en_el_plano_no_va_nada_de_lo_que_escribio_la_persona(self):
        receta = la_receta(nombre={"es": "SECRETO-NOMBRE", "en": "SECRETO-NAME"}, descripcion={"es": "SECRETO-DESCRIPCION"})
        receta["armado"][0]["texto"] = {"es": "SECRETO-PASO"}
        recibir_proyecto.recibir(self.raiz, self.paquete(receta), "ana-perez")
        carpeta = os.path.join(self.raiz, "galeria", "letrero-de-ana", "planos")
        self.assertTrue(os.listdir(carpeta))
        for nombre in os.listdir(carpeta):
            svg = self.leer("galeria", "letrero-de-ana", "planos", nombre).decode("utf-8")
            self.assertNotIn("SECRETO", svg)
            self.assertNotIn("ana-perez", svg)

    def test_un_dibujo_que_no_es_un_plano_no_se_guarda(self):
        """Uno dibuja y otro revisa: Python lee el SVG ya escrito con una lista blanca, sin conocer al que lo dibujó."""
        recibir_proyecto.recibir(self.raiz, self.paquete(), "ana-perez")
        bueno = self.leer("galeria", "letrero-de-ana", "planos", "digito.svg").decode("utf-8")
        self.assertEqual(recibir_proyecto.plano_malo(bueno), "")
        self.assertEqual(bueno.count("<g>"), 1)
        con = lambda algo: bueno.replace("<g>", "<g>" + algo)  # noqa: E731
        malos = {
            "código": con("<script>alert(1)</script>"),
            "un enlace": con('<a href="https://ejemplo.invalid"><text>x</text></a>'),
            "una imagen de afuera": con('<image href="https://ejemplo.invalid/x.png" width="10" height="10"/>'),
            "otra página adentro": con("<foreignObject><p>hola</p></foreignObject>"),
            "un manejador": bueno.replace('<rect class="papel"', '<rect onload="alert(1)" class="papel"'),
            "un estilo en línea": bueno.replace('<rect class="papel"', '<rect style="fill:red" class="papel"'),
            "un estilo que sale a buscar algo": bueno.replace("<style>", "<style>@import 'https://ejemplo.invalid/x.css';"),
            "un estilo con una dirección": bueno.replace("<style>", "<style>.papel{fill:url(https://ejemplo.invalid/x)}"),
            "una entidad": '<!DOCTYPE svg [<!ENTITY a "aaaa">]>' + bueno,
            "una instrucción": '<?xml-stylesheet href="https://ejemplo.invalid/x.css"?>' + bueno,
            "un comentario": con("<!-- hola -->"),
            "otra cosa que no es SVG": "<html><body>hola</body></html>",
            "un SVG sin su espacio de nombres": "<svg><g/></svg>",
            "un SVG a medias": bueno[:len(bueno) // 2],
            "nada": "",
            "demasiado": bueno.replace("<g>", "<g>" + "<path d=\"M0 0\"/>" * 60000),
            "algo que no es texto": None,
        }
        for nombre, svg in malos.items():
            with self.subTest(nombre):
                self.assertNotEqual(svg, bueno)
                self.assertNotEqual(recibir_proyecto.plano_malo(svg), "")

    def test_si_lo_que_vuelve_de_node_no_son_los_planos_no_se_guarda_nada(self):
        receta = {**la_receta(), "autor": "ana-perez"}
        buenos = recibir_proyecto.planos([receta])
        self.assertEqual(list(buenos), ["letrero-de-ana"])
        self.assertEqual(sorted(buenos["letrero-de-ana"]), sorted(p["id"] for p in receta["piezas"]))
        svg = buenos["letrero-de-ana"]["digito"]
        hecho = lambda salida, codigo=0: subprocess.CompletedProcess([], codigo, json.dumps(salida).encode("utf-8"))  # noqa: E731
        casos = {
            "otra pieza": hecho({"letrero-de-ana": {"digito": svg, "../../README": svg}}),
            "falta una pieza": hecho({"letrero-de-ana": {}}),
            "otro proyecto": hecho({"otro": {"digito": svg}}),
            "un dibujo con código": hecho({"letrero-de-ana": {"digito": svg.replace("<g>", "<g><script>x</script>")}}),
            "no es una lista de planos": hecho([svg]),
            "node falló": hecho({"letrero-de-ana": {"digito": svg}}, 1),
        }
        for nombre, respuesta in casos.items():
            with self.subTest(nombre), mock.patch.object(recibir_proyecto.subprocess, "run", return_value=respuesta):
                with self.assertRaises(ValueError):
                    recibir_proyecto.planos([receta])
        for nombre, error in (("sin node", FileNotFoundError()), ("node se queda pegado", subprocess.TimeoutExpired("node", 1))):
            with self.subTest(nombre), mock.patch.object(recibir_proyecto.subprocess, "run", side_effect=error):
                with self.assertRaises(ValueError):
                    recibir_proyecto.planos([receta])
        # Y con un catálogo que ya tiene un proyecto, revisar lo dice en vez de caerse.
        recibir_proyecto.recibir(self.raiz, self.paquete(), "ana-perez")
        with mock.patch.object(recibir_proyecto.subprocess, "run", side_effect=FileNotFoundError()):
            self.assertTrue(any("falta node" in p for p in revisar.problemas(self.raiz)))
            self.assertTrue(any("falta node" in p for p in recibir_proyecto.armar_paginas(self.raiz)))

    def test_las_recetas_van_a_node_por_la_entrada_y_sin_el_entorno(self):
        """Nada de lo que escribió la persona va como argumento, y node no recibe ninguna credencial del entorno."""
        receta = {**la_receta(), "autor": "ana-perez"}
        de_verdad = subprocess.run
        visto = {}

        def espia(orden, **opciones):
            visto.update(orden=orden, opciones=opciones)
            return de_verdad(orden, **opciones)

        with mock.patch.dict(os.environ, {"GH_TOKEN": "SECRETO-DE-PRUEBA", "CUERPO": "SECRETO-DE-PRUEBA"}):
            with mock.patch.object(recibir_proyecto.subprocess, "run", side_effect=espia):
                recibir_proyecto.planos([receta])
        self.assertEqual(len(visto["orden"]), 2)
        self.assertEqual((visto["orden"][0], os.path.basename(visto["orden"][1])), ("node", "planos.mjs"))
        self.assertEqual(list(visto["opciones"]["env"]), ["PATH"])
        self.assertEqual(json.loads(visto["opciones"]["input"].decode("utf-8")), [receta])

    def test_revisar_nota_un_plano_cambiado_a_mano(self):
        recibir_proyecto.recibir(self.raiz, self.paquete(), "ana-perez")
        self.assertEqual(revisar.problemas(self.raiz), [])
        plano = os.path.join(self.raiz, "galeria", "letrero-de-ana", "planos", "digito.svg")
        with open(plano, encoding="utf-8") as f:
            bueno = f.read()
        with open(plano, "w", encoding="utf-8") as f:
            f.write(bueno.replace(">150</text>", ">510</text>"))
        self.assertTrue(any("planos/digito.svg no está al día" in p for p in revisar.problemas(self.raiz)))
        os.remove(plano)
        self.assertTrue(any("planos/digito.svg no está al día" in p for p in revisar.problemas(self.raiz)))
        with open(plano, "w", encoding="utf-8") as f:
            f.write(bueno)
        with open(os.path.join(os.path.dirname(plano), "otro.svg"), "w", encoding="utf-8") as f:
            f.write(bueno)
        self.assertTrue(any("planos/otro.svg: sobra" in p for p in revisar.problemas(self.raiz)))

    def test_revisar_nota_lo_que_se_cambia_a_mano(self):
        recibir_proyecto.recibir(self.raiz, self.paquete(), "ana-perez")
        self.assertEqual(revisar.problemas(self.raiz), [])
        foto = os.path.join(self.raiz, "galeria", "letrero-de-ana", "foto.jpg")
        with open(foto, "wb") as f:
            f.write(con_datos_de_camara(la_foto()))
        self.assertTrue(any("foto.jpg" in p for p in revisar.problemas(self.raiz)))
        with open(foto, "wb") as f:
            f.write(la_foto())
        with open(os.path.join(self.raiz, "galeria", "letrero-de-ana", "README.md"), "a", encoding="utf-8") as f:
            f.write("\n[Compra aquí](https://ejemplo.invalid)\n")
        self.assertTrue(any("README.md" in p for p in revisar.problemas(self.raiz)))
        self.assertEqual(recibir_proyecto.armar_paginas(self.raiz), [])
        with open(os.path.join(self.raiz, "galeria", "letrero-de-ana", "instalar.sh"), "w") as f:
            f.write("echo hola\n")
        self.assertTrue(any("sobra" in p for p in revisar.problemas(self.raiz)))
        os.remove(os.path.join(self.raiz, "galeria", "letrero-de-ana", "instalar.sh"))
        os.remove(os.path.join(self.raiz, "fotos", "letrero-de-ana.json"))
        self.assertTrue(any("le falta su foto" in p for p in revisar.problemas(self.raiz)))

    def test_el_workflow_sabe_como_le_fue(self):
        """Lo que recibir_proyecto.py deja en $GITHUB_OUTPUT: el id si entró, o una frase fija si no."""
        salida = os.path.join(self.tmp, "salida.txt")
        entorno = {"GITHUB_OUTPUT": salida, "CUERPO": FORMULARIO_PROYECTO.format(ADJUNTO), "AUTOR": "ana-perez"}
        with mock.patch.dict(os.environ, entorno), mock.patch.object(recibir_proyecto, "bajar", return_value=self.paquete()) as baja:
            recibir_proyecto.principal(self.raiz)
        baja.assert_called_once_with(ADJUNTO)
        with open(salida, encoding="utf-8") as f:
            self.assertEqual(f.read(), "recibido=si\nid=letrero-de-ana\n")
        os.remove(salida)
        with mock.patch.dict(os.environ, {**entorno, "CUERPO": "Hola"}), mock.patch.object(recibir_proyecto, "bajar") as baja:
            recibir_proyecto.principal(self.raiz)
        baja.assert_not_called()
        with open(salida, encoding="utf-8") as f:
            self.assertEqual(f.read(), f"recibido=no\nmotivo={recibir_proyecto.SIN_PAQUETE}\n")

    def test_los_motivos_son_de_una_linea(self):
        for motivo in (recibir_proyecto.SIN_PAQUETE, recibir_proyecto.VARIOS, recibir_proyecto.NO_BAJA, recibir_proyecto.NO_ES,
                       recibir_proyecto.RECETA, recibir_proyecto.FOTO, recibir_proyecto.CUENTA, recibir_proyecto.SIN_NOMBRE):
            self.assertNotIn("\n", motivo)
            self.assertNotIn("@", motivo)


@unittest.skipUnless(shutil.which("git") and shutil.which("bash"), "sin git o sin bash")
class Proponer(unittest.TestCase):
    """`proponer_proyecto.sh` contra un repositorio de verdad, en una carpeta temporal."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.entorno = {"PATH": os.environ["PATH"], "HOME": self.tmp, "GIT_CONFIG_GLOBAL": os.devnull,
                        "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}
        self.trabajo = copia(os.path.join(self.tmp, "trabajo"))
        self.git(self.trabajo, "init", "--quiet", "-b", "main")
        self.git(self.trabajo, "add", "-A")
        self.git(self.trabajo, "commit", "--quiet", "-m", "El catálogo")
        self.origen = os.path.join(self.tmp, "origen.git")
        self.git(self.tmp, "clone", "--quiet", "--bare", self.trabajo, self.origen)

    def git(self, donde, *args):
        r = subprocess.run(["git", "-c", "user.name=Prueba", "-c", "user.email=prueba@users.noreply.github.com", *args],
                           cwd=donde, env=self.entorno, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def proponer(self, ident="letrero-de-ana", autor="ana-perez", numero="12"):
        return subprocess.run(["bash", "herramientas/proponer_proyecto.sh"], cwd=self.trabajo, capture_output=True, text=True,
                              env={**self.entorno, "ID": ident, "AUTOR": autor, "NUMERO": numero, "ORIGEN": self.origen,
                                   "SALIDA": self.tmp})

    def test_queda_en_su_rama_y_no_en_la_principal(self):
        antes = self.git(self.origen, "rev-parse", "main")
        recibir_proyecto.recibir(self.trabajo, paquete.armar(la_receta(), la_foto(), la_foto()), "ana-perez")
        r = self.proponer()
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual(self.git(self.origen, "rev-parse", "main"), antes, "a main no llega nada sin una persona")
        cambiados = sorted(self.git(self.origen, "show", "--name-only", "--format=", "proyecto-12").split())
        self.assertEqual(cambiados, ["fotos/index.json", "fotos/letrero-de-ana.json", "galeria/README.md",
                                     "galeria/letrero-de-ana/README.md", "galeria/letrero-de-ana/foto.jpg",
                                     "galeria/letrero-de-ana/planos/digito.svg",
                                     "proyectos/index.json", "proyectos/letrero/letrero-de-ana.json"])
        self.assertIn("Proyecto: letrero-de-ana (#12)", self.git(self.origen, "log", "--format=%s", "proyecto-12"))
        with open(os.path.join(self.tmp, "cuerpo-pr.md"), encoding="utf-8") as f:
            cuerpo = f.read()
        self.assertIn("Closes #12", cuerpo)
        self.assertIn("`letrero-de-ana`", cuerpo)
        self.assertIn("@ana-perez", cuerpo)

    def test_datos_raros_no_corren(self):
        recibir_proyecto.recibir(self.trabajo, paquete.armar(la_receta(), la_foto(), la_foto()), "ana-perez")
        ramas = self.git(self.origen, "branch", "--list")
        for raro in ({"numero": "12; echo hola"}, {"ident": "letrero; rm -rf ."}, {"ident": "../x"}, {"autor": "ana; echo"},
                     {"autor": "$(echo x)"}):
            with self.subTest(raro):
                self.assertNotEqual(self.proponer(**raro).returncode, 0)
        self.assertEqual(self.git(self.origen, "branch", "--list"), ramas)

    def test_sin_nada_nuevo_no_propone(self):
        self.assertNotEqual(self.proponer().returncode, 0)
        self.assertNotIn("proyecto-12", self.git(self.origen, "branch", "--list"))


@unittest.skipUnless(shutil.which("git") and shutil.which("bash"), "sin git o sin bash")
class Guardar(unittest.TestCase):
    """`guardar_aporte.sh` contra un repositorio de verdad, en una carpeta temporal."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.entorno = {"PATH": os.environ["PATH"], "HOME": self.tmp, "GIT_CONFIG_GLOBAL": os.devnull,
                        "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}
        self.trabajo = copia(os.path.join(self.tmp, "trabajo"))
        self.git(self.trabajo, "init", "--quiet", "-b", "main")
        self.git(self.trabajo, "add", "-A")
        self.git(self.trabajo, "commit", "--quiet", "-m", "El catálogo")
        self.origen = os.path.join(self.tmp, "origen.git")
        self.git(self.tmp, "clone", "--quiet", "--bare", self.trabajo, self.origen)

    def git(self, donde, *args):
        r = subprocess.run(["git", "-c", "user.name=Prueba", "-c", "user.email=prueba@users.noreply.github.com", *args],
                           cwd=donde, env=self.entorno, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def guardar(self, donde, cuerpo, numero="7"):
        salida = os.path.join(self.tmp, "salida.txt")
        open(salida, "w").close()
        r = subprocess.run(["bash", "herramientas/guardar_aporte.sh"], cwd=donde, capture_output=True, text=True,
                           env={**self.entorno, "CUERPO": cuerpo, "ORIGEN": self.origen, "NUMERO": numero,
                                "GITHUB_OUTPUT": salida})
        with open(salida, encoding="utf-8") as f:
            return r, f.read().strip()

    def en_el_origen(self):
        return json.loads(self.git(self.origen, "show", "main:aprendizaje/reglas.json"))

    def test_guarda_en_la_rama_principal(self):
        r, salida = self.guardar(self.trabajo, FORMULARIO.format(f"{TIPOS[0]}.{REGLAS[0]}:2"))
        self.assertEqual((r.returncode, salida), (0, "sumo=si"), r.stderr)
        self.assertEqual(self.en_el_origen()["reglas"], {REGLAS[0]: 2})
        self.assertIn("Aprendizaje: aporte #7", self.git(self.origen, "log", "--format=%s", "main"))
        cambiados = self.git(self.origen, "show", "--name-only", "--format=", "main").split()
        self.assertEqual(sorted(cambiados), ["aprendizaje/index.json", "aprendizaje/reglas.json"])

    def test_parte_de_lo_ultimo_que_hay(self):
        """Otro aporte llegó primero: este no lo pisa, se suma encima."""
        otro = os.path.join(self.tmp, "otro")
        self.git(self.tmp, "clone", "--quiet", self.origen, otro)
        r, _ = self.guardar(otro, FORMULARIO.format(f"{TIPOS[1]}.{REGLAS[1]}:1"), "8")
        self.assertEqual(r.returncode, 0, r.stderr)
        r, salida = self.guardar(self.trabajo, FORMULARIO.format(f"{TIPOS[0]}.{REGLAS[0]}:2"), "9")
        self.assertEqual((r.returncode, salida), (0, "sumo=si"), r.stderr)
        datos = self.en_el_origen()
        self.assertEqual((datos["aportes"], datos["reglas"]), (2, {REGLAS[0]: 2, REGLAS[1]: 1}))
        self.assertEqual(len(self.git(self.origen, "log", "--format=%s", "main").split("\n")) - 1, 3)

    def test_sin_aporte_no_guarda(self):
        antes = self.git(self.origen, "rev-parse", "main")
        r, salida = self.guardar(self.trabajo, "Hola, ¿cómo instalo Talla?")
        self.assertEqual((r.returncode, salida), (0, "sumo=no"), r.stderr)
        self.assertEqual(self.git(self.origen, "rev-parse", "main"), antes)

    def test_un_numero_raro_no_corre(self):
        antes = self.git(self.origen, "rev-parse", "main")
        r, salida = self.guardar(self.trabajo, FORMULARIO.format(f"{TIPOS[0]}.{REGLAS[0]}:2"), "7; echo hola")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(salida, "")
        self.assertEqual(self.git(self.origen, "rev-parse", "main"), antes)


if __name__ == "__main__":
    unittest.main()
