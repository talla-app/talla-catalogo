"""Formato y validación de una receta de Talla. Solo datos: de una receta nunca se ejecuta nada.

Una receta describe QUÉ hacer, nunca CÓMO moverse. No trae código G, ni coordenadas de máquina, ni velocidades: trae contornos en
milímetros y operaciones de un tipo conocido con números dentro de rangos conocidos. Con esos números la interfaz arma la vista
previa y el host arma el código G, para que lo que ves sea lo que se corta. Una receta que llega de la IA o de la comunidad pasa
por aquí antes de tocar el disco.

Este archivo es el MISMO en talla (bin/) y en talla-catalogo (herramientas/): si cambia aquí, cambia allá (las pruebas de los dos
repos lo revisan), y la misma regla vive en ui/receta.js (validarReceta). Casos compartidos en pruebas/casos.json (sección
«recetas»). Es el `validador` de la pieza «catálogo» (bin/catalogo.py, app.json → catalogo): el índice, la descarga, la huella y lo
instalado son de la pieza; aquí solo `validar`, `FORMATO`, `CATEGORIAS`, `ESTILOS` y `CAMPOS`.

{
  "formato": 2,
  "id": "banco-nordico",                      # minúsculas, números y guiones (≤ 60)
  "categoria": "banco",                       # el TIPO de objeto: una de CATEGORIAS. De aquí sale qué peso aguanta
  "estilo": "escandinavo",                    # opcional, una clave de ESTILOS, con sus propiedades de medida
  "nombre": {"es": "…", "en": "…"},           # ≤ 80 caracteres; «es» obligatorio
  "descripcion": {"es": "…"},                 # ≤ 200
  "material": {"tipo": "mdf", "grueso": 15,   # tipo: uno de MATERIALES; grueso y plancha en mm
               "plancha": [1520, 2440]},
  "materiales": {"acrilico-5": {"tipo": "acrilico", "grueso": 5,   # opcional: de 1 a MAX_MATERIALES más, cada uno con
                                "plancha": [600, 900]}},          # su clave; la pieza que va en uno lo dice
  "union": "caja-y-espiga",                   # una de UNIONES: así se pide «con o sin tornillos»
  "parametros": {"ancho": 900, "alto": 450},  # los que la persona mueve; nombre [a-z][a-z0-9_]*, valor en MM
  "piezas": [{
    "id": "lateral", "cantidad": 2,
    "material": "acrilico-5",                         # opcional: una clave de «materiales»; sin él, va en «material»
    "contorno": [["M", 0, 0], ["L", 300, 0], ["Z"]],   # cerrado, en mm, cara arriba
    "huecos": [[["M", 40, 40], ["L", 80, 40], ["Z"]]], # opcional
    "operaciones": [{"tipo": "contorno", "fresa": "recta-6", "profundidad": 15, "pasada": 3,
                     "lado": "fuera", "puentes": 4}]
  }],
  "ensamble": [{"pieza": "lateral", "copia": 0, "pos": [0, 0, 0], "rot": [0, 90, 0],
                "explota": [-220, 0, 0]}],   # explota: a dónde se va en la vista explosionada
  "armado": [{"paso": 1, "texto": {"es": "…"}, "piezas": ["lateral"]}],
  "extras": [{"id": "barra", "forma": "barra-redonda", "material": "acero",   # opcional: lo que NO corta la CNC
              "medidas": [10], "largo": 600, "cantidad": 1, "corte": "mano"}],
  "autor": "…", "etiquetas": ["…"]            # opcionales
  "para": {"marca": "…", "modelo": "…", "anio": "…", "pieza": "…"},   # opcional, en un repuesto: para qué es
  "ajuste": {"tipo": "justo", "holgura": 0.2}  # opcional, en un repuesto: cómo calza con la pieza original, en mm
}

Los `extras` son parte del proyecto pero no de la máquina: una barra de fierro, un tubo, un listón. Se ponen en `ensamble` con
su id, igual que una pieza, y nunca llevan operaciones. Sin ellos, una repisa con barra se dibujaba como dos tablas en el aire.

`materiales` es para un proyecto de más de un material o de más de un grueso: una lámpara con la base de terciado y el
cuerpo de acrílico. Cada pieza va en un solo material, y cada material se corta aparte, con su fresa y en sus planchas.
Una receta sin `materiales` es de un solo material, como siempre. Dos materiales del mismo tipo y el mismo grueso son el
mismo y no pueden estar dos veces, y cada clave la usa al menos una pieza.
"""
import math
import re

FORMATO = 2
# Los formatos que todavía se leen. El 1 llamaba «categoria» a la familia («mueble») y no tenía «estilo»; `migrar` lo sube.
FORMATOS_LEIDOS = (1, 2)

# El tipo de objeto, y es más que una etiqueta para buscar: dice cuánto peso tiene que aguantar (ui/motor/resiste.js → CARGAS).
# Un «banco» aguanta a una persona sentada; una «lampara» no aguanta a nadie. Por eso cambió de significado en el formato 2:
# antes decía la familia («mueble»), que no alcanza para calcular nada.
# Van ordenados por familia: «mesa» sola no dice si es de comedor, de centro o de terraza, y cada una mide distinto. La familia
# es para encontrar el tipo en la pantalla; en la receta va el tipo, no la familia.
SECCIONES = {
    "asientos": ("silla", "sitial", "piso", "piso-bar", "banco", "banca", "sofa"),
    "mesas": ("mesa", "mesa-centro", "mesa-lateral", "mesa-terraza", "escritorio"),
    "dormitorio": ("cama", "velador"),
    "guardar": ("repisa", "estante", "mueble", "caja", "organizador"),
    "luz": ("lampara", "lampara-pie", "lampara-techo", "aplique"),
    "adorno": ("espejo", "reloj", "letrero", "decoracion", "trofeo"),
    "juegos": ("bartop", "arcade", "control-arcade", "base-de-baile", "taca-taca", "taca-taca-grande", "tablero-de-juego"),
    "repuestos": ("repuesto",),
    "otros": ("maceta", "juguete", "utensilio", "soporte", "pieza"),
}
CATEGORIAS = tuple(t for ts in SECCIONES.values() for t in ts)


def _tipo(medidas, materiales, grueso, cuelga="", intemperie=False):
    return {"medidas": medidas, "materiales": materiales, "grueso": grueso, "cuelga": cuelga, "intemperie": intemperie}


# La ficha de cada tipo de objeto: lo que se sabe de él ANTES de diseñarlo.
#   medidas     lo que mide normalmente, en mm, como (desde, hasta). «asiento» y «cubierta» son alturas desde el suelo.
#   materiales  en qué se hace bien, del mejor al que también sirve. Un asiento no va en MDF; lo que cuelga va en algo liviano.
#   grueso      entre cuánto y cuánto conviene la plancha, en mm.
#   cuelga      "" (se apoya), "pared" o "techo". Lo que cuelga tiene que pesar poco y traer por dónde fijarlo.
#   intemperie  vive afuera: el agua tiene que correr, y el MDF no sirve.
# Son medidas de manual y criterio de taller, no una norma ni una medición. No se usan para rechazar una receta: van al pedido
# de la IA (bin/receta.py) y a la explicación de la pantalla, y de aquí sale el material y el grueso que Talla sugiere
# (ui/motor/muestras.js → PERFILES y sugiere; pruebas/test_app.py revisa que las dos tablas sean la misma).
TIPOS = {
    "silla": _tipo({"asiento": (430, 470), "ancho": (400, 480), "fondo": (400, 450), "alto": (780, 900)}, ("terciado", "pino", "nativa"), (15, 20)),
    "sitial": _tipo({"asiento": (380, 430), "ancho": (600, 800), "fondo": (500, 650), "alto": (700, 850)}, ("terciado", "pino", "nativa"), (18, 20)),
    "piso": _tipo({"asiento": (430, 480), "ancho": (300, 380)}, ("terciado", "pino", "nativa"), (18, 20)),
    "piso-bar": _tipo({"asiento": (630, 780), "ancho": (320, 400)}, ("terciado", "pino", "nativa"), (18, 20)),
    "banco": _tipo({"asiento": (430, 470), "ancho": (800, 1400), "fondo": (300, 400)}, ("terciado", "pino", "nativa", "mdf"), (15, 20)),
    "banca": _tipo({"asiento": (430, 460), "ancho": (1000, 1500), "fondo": (400, 500), "alto": (800, 900)}, ("pino", "nativa", "terciado"), (18, 30)),
    "sofa": _tipo({"asiento": (400, 450), "ancho": (1400, 2000), "fondo": (750, 900), "alto": (750, 900)}, ("terciado", "pino"), (18, 20)),
    "mesa": _tipo({"cubierta": (730, 760), "ancho": (1200, 1800), "fondo": (750, 900)}, ("terciado", "pino", "nativa", "mdf"), (18, 30)),
    "mesa-centro": _tipo({"cubierta": (350, 450), "ancho": (800, 1200), "fondo": (450, 650)}, ("terciado", "pino", "nativa", "mdf"), (15, 18)),
    "mesa-lateral": _tipo({"cubierta": (500, 600), "ancho": (350, 500), "fondo": (350, 500)}, ("terciado", "pino", "mdf", "nativa"), (12, 18)),
    "mesa-terraza": _tipo({"cubierta": (720, 750), "ancho": (700, 1500), "fondo": (700, 900)}, ("pino", "nativa", "terciado"), (18, 30), intemperie=True),
    "escritorio": _tipo({"cubierta": (720, 750), "ancho": (1000, 1500), "fondo": (550, 700)}, ("terciado", "mdf", "pino"), (18, 20)),
    "cama": _tipo({"cubierta": (250, 400), "ancho": (900, 2000), "largo": (1900, 2000)}, ("pino", "terciado", "nativa"), (18, 30)),
    "velador": _tipo({"cubierta": (450, 600), "ancho": (350, 500), "fondo": (300, 400)}, ("mdf", "terciado", "pino"), (12, 18)),
    "repisa": _tipo({"ancho": (400, 1200), "fondo": (150, 300)}, ("pino", "terciado", "mdf", "nativa"), (15, 20), cuelga="pared"),
    "estante": _tipo({"alto": (800, 1900), "ancho": (600, 900), "fondo": (250, 350)}, ("terciado", "mdf", "pino"), (15, 18)),
    "mueble": _tipo({"alto": (700, 900), "ancho": (600, 1200), "fondo": (350, 500)}, ("mdf", "terciado", "pino"), (15, 18)),
    "caja": _tipo({"ancho": (150, 500)}, ("terciado", "mdf", "pino", "acrilico"), (6, 18)),
    "organizador": _tipo({"ancho": (150, 400)}, ("mdf", "terciado", "acrilico"), (3, 9)),
    "lampara": _tipo({"alto": (300, 500), "diametro": (150, 350)}, ("terciado", "acrilico", "mdf"), (3, 9)),
    "lampara-pie": _tipo({"alto": (1300, 1700), "diametro": (300, 450)}, ("terciado", "pino", "mdf"), (9, 18)),
    "lampara-techo": _tipo({"alto": (150, 350), "diametro": (250, 500)}, ("terciado", "acrilico", "policarbonato"), (3, 6), cuelga="techo"),
    "aplique": _tipo({"alto": (150, 350), "ancho": (120, 250), "fondo": (80, 150)}, ("terciado", "acrilico", "mdf"), (3, 9), cuelga="pared"),
    "espejo": _tipo({"alto": (400, 1500), "ancho": (300, 800)}, ("mdf", "terciado", "pino"), (9, 18), cuelga="pared"),
    "reloj": _tipo({"diametro": (200, 400)}, ("mdf", "terciado", "acrilico"), (3, 9), cuelga="pared"),
    "letrero": _tipo({"alto": (150, 600), "ancho": (300, 1200)}, ("mdf", "pvc", "acrilico", "aluminio-compuesto", "terciado"), (3, 15)),
    "decoracion": _tipo({}, ("mdf", "terciado", "acrilico"), (3, 15)),
    "trofeo": _tipo({"alto": (150, 350)}, ("acrilico", "mdf", "terciado"), (3, 15)),
    # Los juegos. Sus medidas son criterio de taller, como las demás: no salieron de un plano ni de una norma.
    "bartop": _tipo({"alto": (550, 700), "ancho": (450, 560), "fondo": (400, 550)}, ("mdf", "terciado"), (12, 18)),
    # El arcade de pie y el taca taca grande llevan piezas más largas que la superficie de corte: las parte la app (EMPALMAN).
    "arcade": _tipo({"alto": (1500, 1750), "ancho": (500, 650), "fondo": (450, 580)}, ("mdf", "terciado"), (15, 18)),
    "control-arcade": _tipo({"ancho": (300, 450), "fondo": (200, 280), "alto": (60, 120)}, ("mdf", "terciado", "acrilico"), (6, 12)),
    "base-de-baile": _tipo({"ancho": (800, 900), "fondo": (800, 900), "alto": (25, 60)}, ("terciado", "pino"), (15, 18)),
    "taca-taca": _tipo({"ancho": (600, 850), "fondo": (350, 450), "alto": (100, 180)}, ("mdf", "terciado", "pino"), (9, 18)),
    "taca-taca-grande": _tipo({"ancho": (1200, 1450), "fondo": (650, 780), "alto": (850, 900)}, ("mdf", "terciado", "pino"),
                              (15, 18)),
    "tablero-de-juego": _tipo({"ancho": (250, 500)}, ("mdf", "terciado", "acrilico"), (3, 12)),
    # Un repuesto: una pieza plana o en capas. Su medida la manda la pieza con que tiene que calzar, no una costumbre.
    "repuesto": _tipo({"ancho": (20, 400)}, ("acrilico", "pvc", "policarbonato", "terciado", "mdf"), (3, 18)),
    "maceta": _tipo({"alto": (200, 500), "ancho": (200, 500)}, ("pino", "terciado", "nativa", "pvc"), (10, 18), intemperie=True),
    "juguete": _tipo({}, ("terciado", "pino", "nativa"), (6, 18)),
    "utensilio": _tipo({}, ("nativa", "pino"), (18, 25)),
    "soporte": _tipo({}, ("terciado", "mdf", "acrilico"), (6, 15)),
    "pieza": _tipo({}, ("mdf", "terciado", "acrilico"), (3, 18)),
}
#: Cómo se dice cada medida de la ficha. Los nombres son los de «parametros»: minúsculas y sin tildes.
MEDIDAS_TIPO = {
    "asiento": "asiento a {a}–{b} mm del suelo", "cubierta": "cubierta a {a}–{b} mm del suelo", "alto": "alto total de {a}–{b} mm",
    "ancho": "ancho de {a}–{b} mm", "fondo": "fondo de {a}–{b} mm", "largo": "largo de {a}–{b} mm",
    "diametro": "diámetro de {a}–{b} mm",
}


#: Lo que la ficha de un juego le dice a la IA además de sus medidas: de qué partes se arma, qué se compra hecho y no se
#: diseña, qué no corta la CNC (va en «extras») y qué parte no es de Talla. Lo mismo que lee la persona antes de elegir el
#: tipo (ui/app.js → NOTA_TIPO). Cada pieza cabe en la superficie de corte: la medida va en el pedido, con lo elegido.
#: La base de baile: con cuántos kilos al medio de un panel se calcula (ui/motor/resiste.js → CARGAS) y, con ese peso, la luz
#: sin apoyo que aguanta un panel de ese material, ese grueso y ese ancho, en mm. pruebas/test_app.py saca la cuenta de nuevo
#: con los números del motor.
SALTO = {"kg": 300, "material": "terciado", "grueso": 18, "ancho": 280, "luz": 150}
_CABE = ("Cada pieza cabe entera en la superficie de corte de la máquina: lo que saldría más grande se hace en piezas que "
         "se unen.")
#: Las piezas largas. En qué tipos de objeto la app parte en dos una pieza que no cabe en la superficie de corte, cuántas a
#: lo más, y los números que el pedido repite del motor (ui/motor/empalmes.js: Em.TIPOS, Em.MAX, Em.TAPA, Em.LEJOS, Em.GRUESO).
#: La IA dibuja la pieza entera: las dos partes y la cubrejunta las pone la app. pruebas/test_app.py revisa que no se separen.
EMPALMAN = ("arcade", "taca-taca-grande")
MAX_EMPALMES = 10
EMPALME = {"tapa": 100, "lejos": 10, "grueso": (12, 30)}
#: Lo que queda libre alrededor de la mitad de una pieza larga, en mm: la cubrejunta y el aire de la junta a cada lado.
FRANJA_EMPALME = 2 * EMPALME["tapa"] + 2 * EMPALME["lejos"]
_LARGA = (
    "Una pieza de este tipo de objeto puede ser más larga que la superficie de corte de la máquina. Dibújala entera, de "
    "una sola pieza: la app la parte en dos cerca de su mitad y le pone una cubrejunta, una tabla pegada y atornillada "
    "sobre la junta. No dibujes tú las dos partes ni la cubrejunta.",
    f"En los {FRANJA_EMPALME} mm alrededor de la mitad de una pieza larga, sus dos lados largos van rectos y no hay huecos, "
    "cajas, calados, adornos ni componentes: por ahí pasa la junta.",
    f"Una pieza larga va en material de {EMPALME['grueso'][0]} a {EMPALME['grueso'][1]} mm. Ese empalme no está probado: no "
    "le pongas peso encima de la junta.")
_ELECTRICA = ("La parte eléctrica y la electrónica no son de este diseño: no las dibujes ni las expliques en el armado. El "
              "diseño deja el lugar y las aberturas.")
# Los repuestos: una pieza plana o en capas que reemplaza o acompaña a otra (un soporte, una tapa, un espaciador).
#: Lo que NO se hace como repuesto, lo pida quien lo pida: de eso depende la seguridad de alguien. La misma regla va a la
#: pantalla antes de elegir el tipo (ui/app.js), al pedido de la IA y a la revisión de quien junta un proyecto en el
#: catálogo (CONTRIBUTING.md).
NO_REPUESTO = ("frenos", "dirección", "suspensión", "cinturones", "anclajes de asiento", "ruedas", "piezas del motor", "gas",
               "electricidad de red", "sillas de niños", "cascos")
REGLA_REPUESTO = ("Nada de lo que dependa la seguridad: " + ", ".join(NO_REPUESTO) + ". De un auto, solo interior y soportes "
                  "de accesorios, y nada cerca del motor (el acrílico y el PVC se ablandan con el calor).")
#: Para qué es un repuesto, en palabras de la persona: el tope de letras de cada dato. Es texto de afuera: en la pantalla
#: va con esc() y data-sin-traducir, y en el pedido va como dato, nunca como instrucción.
PARA = {"marca": 40, "modelo": 60, "anio": 12, "pieza": 80}
#: Cómo tiene que calzar con la pieza original, y la holgura que Talla sugiere para cada ajuste, en mm. Es criterio de
#: taller, no una medición: la persona la cambia.
AJUSTES = {"apretado": 0.0, "justo": 0.2, "suelto": 0.5}
HOLGURA = (0.0, 3.0)
#: Lo que la IA responde, en vez de una receta, cuando le piden un repuesto de la lista de arriba. Y el tope de su frase.
NO_SE_DISENA = "no_se_disena"
MAX_NEGADO = 300
#: La regla, dicha a la IA. La usan la ficha del tipo, el contrato (cuando la IA elige el tipo) y la conversación.
NO_DISENES = ("No diseñes n" + REGLA_REPUESTO[1:] + " Si te piden una de esas piezas, no la diseñes: responde solo "
              f'{{"{NO_SE_DISENA}": "por qué, en una frase"}}.')


def repuesto_en_el_pedido():
    """Cuando la IA elige el tipo: para qué sirve «repuesto» y qué no se hace con él."""
    return ("«repuesto» es solo para una pieza plana o en capas que reemplaza o acompaña a otra (un soporte, una tapa, un "
            "espaciador). " + NO_DISENES)


_REPUESTO = (
    "Es un repuesto o un accesorio plano: un soporte, una escuadra, una tapa, un espaciador, una perilla, una manilla, una "
    "bandeja. Sale de una plancha: una pieza plana, o varias capas planas que se pegan o se atornillan una sobre otra.",
    "Una pieza de forma libre en 3D (curva en los tres sentidos, hueca o con rosca) no sale de una plancha: haz la versión "
    "plana o en capas más parecida, y di en la descripción qué cambia.",
    NO_DISENES,
    "No es una pieza original. La marca y el modelo sirven solo para saber con qué tiene que calzar: no pongas un logo ni "
    "un nombre de marca en la pieza.",
    _CABE)
#: El tablero más grueso en que se sujeta un botón arcade con su tuerca, en mm (Sanwa OBSN-30 y OBSN-24: «取付板厚：5mm MAX»).
TABLERO_BOTON = 5.0
_BOTONES = (
    f"Un botón se sujeta en un tablero de {TABLERO_BOTON:g} mm o menos. Si el panel es más grueso, pon los botones en una placa "
    "delgada sobre una abertura del panel, o di en el armado que el panel se rebaja por detrás, a mano, alrededor de cada botón.")
DICE_TIPO = {
    "repuesto": _REPUESTO,
    "bartop": (
        "Es un arcade de sobremesa: dos costados con el perfil del mueble y, entre ellos, la base, el fondo, el techo, el "
        "panel de control inclinado y el marco de la pantalla, que va echado atrás. Atrás lleva ranuras o una abertura "
        "para que salga el calor.",
        "La pantalla, la palanca, los botones, el parlante y el ventilador se compran hechos: son aberturas en el panel, "
        "en el marco o en un costado, no piezas.",
        "Los botones, el parlante y el ventilador van en «componentes» de la pieza que los lleva: su recorte lo dibuja la app. "
        "La palanca y la pantalla no están en esa lista: su abertura es un hueco, con la medida que diga la persona.",
        _BOTONES, _ELECTRICA, _CABE),
    "control-arcade": (
        "Es una caja baja con el panel arriba: la palanca a un lado y los botones al otro, con lugar para apoyar las "
        "manos. La base o el fondo se saca con tornillos, para llegar a los cables.",
        "La palanca y los botones se compran hechos: son aberturas en el panel, no piezas.",
        "Los botones van en «componentes» del panel: su recorte lo dibuja la app. La palanca no está en esa lista: su "
        "abertura es un hueco, con la medida que diga la persona.",
        _BOTONES, _ELECTRICA, _CABE),
    "base-de-baile": (
        "Es una plataforma baja que se pisa y sobre la que se salta: nueve paneles en tres filas de tres, y cuatro de "
        "ellos son las flechas. Cada panel se apoya en todo su contorno, y los que se pisan llevan apoyo también al medio.",
        "La plataforma entera mide más que la superficie de corte de una máquina chica: va en paneles sobre un bastidor "
        "de varias piezas, nunca en una sola pieza.",
        f"Tiene que aguantar a una persona que salta: se calcula con {SALTO['kg']} kg al medio de cada tablero que se pisa. "
        f"Con ese peso, un panel de {SALTO['material']} de {SALTO['grueso']} mm y {SALTO['ancho']} mm de ancho aguanta a lo más "
        f"{SALTO['luz']} mm de luz sin apoyo: ponle un apoyo al medio, o apóyalo entero sobre una base. Más delgado, menos luz.",
        "Los sensores de cada flecha se compran hechos: el diseño deja el espacio bajo el panel y por dónde pasan los cables.",
        _ELECTRICA, _CABE),
    "taca-taca": (
        "Es un taca taca de mesa: una cancha con cuatro paredes, un arco en cada punta y agujeros en las paredes largas "
        "por donde pasan las barras.",
        "Las barras no las corta la CNC: van en «extras», como barras o tubos redondos que se compran y se cortan a mano. "
        "El agujero de cada barra es una abertura redonda, un poco más ancha que la barra para que gire.",
        "Los jugadores sí son piezas: planos, con un agujero del diámetro de la barra. Los mangos y la pelota se compran.",
        _CABE),
    "tablero-de-juego": (
        "Es un tablero plano: las casillas van grabadas, o caladas en una capa que se pega sobre otra. Si la persona pide "
        "fichas, son piezas planas y chicas.",
        _CABE),
}
DICE_TIPO["arcade"] = (
    "Es un arcade de pie: dos costados altos con el perfil del mueble y, entre ellos, la base, el techo, el panel de "
    "control, el marco de la pantalla, la marquesina y el fondo. Atrás lleva una tapa que se saca con tornillos, para "
    "llegar a los cables, y ranuras o una abertura para que salga el calor.",
    *DICE_TIPO["bartop"][1:3], _BOTONES, _ELECTRICA,
    "Los costados son las piezas largas. El fondo, la tapa de atrás y lo demás caben enteros en la superficie de corte: si "
    "el fondo es más alto que eso, va en dos o tres tableros.",
    *_LARGA,
    "La cubrejunta de cada costado va por la cara de adentro, a media altura. Si puedes, no apoyes ahí el panel de control "
    "ni una repisa: si adentro no hay lugar, la cubrejunta va por fuera y se ve.")
DICE_TIPO["taca-taca-grande"] = (
    "Es un taca taca de pie, para jugar parado: una cancha con cuatro paredes, un arco en cada punta, agujeros en las "
    "paredes largas por donde pasan las barras, y cuatro patas.",
    *DICE_TIPO["taca-taca"][1:3],
    "La cancha no la corta la CNC: es más grande que la superficie de corte y no puede llevar juntas, porque la pelota "
    "rueda sobre ella. Va en «extras», con forma «tablero» y de madera: un tablero que se compra cortado a medida. Acostada: "
    '"rot": [-90, 0, 0], con su ancho a lo largo de x, su largo a lo largo de y y su espesor hacia arriba. Toca las paredes '
    "sin meterse en ellas, y se apoya en piezas que van por debajo.",
    "Las paredes largas son las piezas largas. Los arcos, las patas y lo demás caben enteros en la superficie de corte.",
    *_LARGA,
    "La cubrejunta de cada pared larga va por fuera: por dentro está la cancha. Las piezas que sostienen la cancha se "
    "atornillan a las dos partes de cada pared, para que la junta no trabaje sola.")


def tipo_en_palabras(tipo):
    """Lo que la ficha del tipo le pide a un diseño, en frases para la IA. Vacío si el tipo no tiene nada que decir."""
    t = TIPOS.get(tipo)
    if not t:
        return []
    ls = []
    if t["medidas"]:
        ls.append("Medidas usuales de este tipo de objeto: "
                  + ", ".join(MEDIDAS_TIPO[k].format(a=a, b=b) for k, (a, b) in t["medidas"].items())
                  + ". Si la persona pide otras medidas, valen las suyas.")
    if t["cuelga"] == "techo":
        ls.append("Cuelga del techo: tiene que pesar poco. Piezas delgadas y caladas, nada macizo, y un punto firme al centro "
                  "de donde colgarlo.")
    elif t["cuelga"] == "pared":
        ls.append("Va fijo a la pared: dale por dónde fijarlo (agujeros para tornillos o un listón atrás) y que pese poco.")
    if t["intemperie"]:
        ls.append("Vive a la intemperie: que el agua corra y no se junte (tablillas separadas o agujeros de desagüe).")
    if tipo in SE_PARA:
        ls.append(SE_PARA[tipo])
    ls += DICE_TIPO.get(tipo, ())
    return ls

# Cómo se leía «categoria» en el formato 1. Lo que no se puede saber queda en «mueble» o «decoracion»: no se inventa un tipo.
CATEGORIAS_1 = ("mueble", "letrero", "trofeo", "caja", "juguete", "utensilio", "pieza", "decoracion")

CAMPOS = {"formato", "id", "categoria", "estilo", "nombre", "descripcion", "material", "materiales", "union", "parametros",
          "piezas", "ensamble", "armado", "extras", "autor", "etiquetas", "para", "ajuste", "replica", "adaptaciones",
          "empalmes"}
# Una réplica de algo que existe (bin/receta_investiga.py): qué copia («de») y las medidas del original que la persona revisó,
# en mm. La pone la app, nunca la IA. Una réplica se publica con el aviso «Basado en…» (bin/proyecto_formato.py).
REPLICA_DE = 80
REPLICA_MEDIDAS = ("alto", "ancho", "fondo", "largo", "diametro", "asiento", "cubierta")
REPLICA_RANGO = (10, 3000)
# Qué cambió del original en una réplica, y por qué, como lo cuenta la IA: hasta MAX_ADAPTACIONES, con tope por campo.
MAX_ADAPTACIONES = 8
ADAPTACION = {"original": 120, "queda": 120, "porque": 200}
# Cuántos materiales más puede llevar un proyecto, además del de «material»: 4 en total.
MAX_MATERIALES = 3
# Las uniones que juntan dos piezas en un mismo plano, canto contra canto: piden el mismo grueso a los dos lados.
MISMO_GRUESO = ("cola-de-milano",)

# Las patas de un estilo, a qué tipos de objeto les tocan. Un mueble se para sobre patas; una caja o una repisa, sobre patas
# o apoyos (en la repisa, la escuadra). Una lámpara, un reloj o un trofeo no llevan patas por el estilo: cómo se paran lo
# dice su ficha (SE_PARA) o la persona. Es lo que muestra la pantalla al mirar el estilo (ui/app.js, con la familia de
# ui/motor/muestras.js: «mueble», «caja», «pared»), y pruebas/test_app.py revisa que no se separen. Antes el pedido decía
# «patas inclinadas y finas» de una lámpara de mesa mid-century, y la IA le ponía patas.
APOYO_ESTILO = {
    **{t: "patas" for t in ("banco", "mesa", "escritorio", "velador", "silla", "piso", "sitial", "piso-bar", "banca", "mesa-centro",
                            "mesa-lateral", "mesa-terraza", "sofa", "cama", "estante", "mueble")},
    **{t: "apoyos" for t in ("caja", "organizador", "maceta", "repisa")},
}
#: Cómo se para un tipo de objeto que no lleva las patas del estilo, si la persona no dice otra cosa. Es lo que dibuja su
#: muestra (ui/motor/muestras.js → LUCES y PLANOS): una base.
SE_PARA = {
    "lampara": "Se para sobre una mesa con una base, no con patas, salvo que la persona pida otra cosa.",
    "lampara-pie": "Se para en el suelo sobre una base ancha, no con patas, salvo que la persona pida otra cosa.",
    "trofeo": "Se para sobre una base, no con patas.",
}

# Los estilos, con sus PROPIEDADES, no solo su nombre. Un estilo no es una palabra que se pone en la ficha: son decisiones de
# medida que se pueden seguir y revisar. `radio` es el rango del radio de las esquinas en mm, `forma` qué hace con las esquinas
# y `peso` cuánto pesa a la vista (FORMAS_ESTILO y PESOS_ESTILO; valen para cualquier objeto, no solo para un mueble), `patas`
# cómo se para, `canto` cómo se termina el borde, `materiales` con qué se hace, y `junta` si el encaje se ve a propósito.
# Esto va al pedido de la IA (contrato()) y a la ficha del proyecto. No se usa para rechazar una receta: el estilo es gusto, no
# seguridad, y una receta linda en otro material sigue siendo cortable.
ESTILOS = {
    "mid-century": {
        "radio": (12.0, 40.0), "forma": "curvas", "peso": "liviano",
        "patas": "inclinadas y finas", "canto": "redondeado",
        "materiales": ("pino", "terciado", "nativa"), "junta": False,
        "dice": {"es": "Esquinas bien redondeadas, piezas finas, madera clara a la vista y ningún adorno pegado.",
                 "en": "Generous rounded corners, slim parts, pale wood on show and no applied ornament."},
    },
    "japandi": {
        "radio": (2.0, 10.0), "forma": "rectas", "peso": "liviano", "patas": "rectas, al ras", "canto": "chaflán",
        "materiales": ("pino", "terciado", "nativa", "mdf"), "junta": True,
        "dice": {"es": "Líneas rectas y calmadas, esquinas apenas suavizadas, el encaje a la vista como único detalle.",
                 "en": "Calm straight lines, barely softened corners, the joint itself as the only detail."},
    },
    "escandinavo": {
        "radio": (8.0, 25.0), "forma": "curvas", "peso": "liviano", "patas": "rectas y separadas", "canto": "redondeado",
        "materiales": ("pino", "terciado", "mdf"), "junta": False,
        "dice": {"es": "Liviano y claro: nada macizo, mucho aire entre las piezas.",
                 "en": "Light and pale: nothing heavy, plenty of air between the parts."},
    },
    "industrial": {
        "radio": (0.0, 6.0), "forma": "chaflan", "peso": "medio", "patas": "marco a la vista", "canto": "vivo",
        "materiales": ("terciado", "mdf", "aluminio-compuesto"), "junta": True,
        "dice": {"es": "Se ve cómo está hecho: tornillos a la vista, cantos vivos, nada tapado.",
                 "en": "You can see how it is made: screws on show, sharp edges, nothing hidden."},
    },
    "brutalista": {
        "radio": (0.0, 2.0), "forma": "vivas", "peso": "macizo", "patas": "zócalo macizo", "canto": "vivo",
        "materiales": ("mdf", "terciado"), "junta": True,
        "dice": {"es": "Bloques macizos, esquinas sin redondear, el peso a la vista.",
                 "en": "Solid blocks, corners left sharp, the weight on show."},
    },
    "shaker": {
        "radio": (3.0, 12.0), "forma": "rectas", "peso": "medio", "patas": "rectas, cuadradas", "canto": "chaflán",
        "materiales": ("pino", "nativa", "mdf"), "junta": False,
        "dice": {"es": "Sencillo y honesto: proporciones tranquilas, nada que no sirva para algo.",
                 "en": "Plain and honest: quiet proportions, nothing that does not do a job."},
    },
    "art-deco": {
        "radio": (6.0, 20.0), "forma": "escalon", "peso": "medio", "patas": "zócalo escalonado", "canto": "chaflán",
        "materiales": ("mdf", "terciado", "acrilico"), "junta": False,
        "dice": {"es": "Simetría, escalones y abanicos: el adorno es geométrico y va calado en la pieza.",
                 "en": "Symmetry, steps and fans: the ornament is geometric and cut into the part."},
    },
    "rustico": {
        "radio": (10.0, 30.0), "forma": "curvas", "peso": "macizo", "patas": "gruesas", "canto": "redondeado",
        "materiales": ("pino", "nativa"), "junta": True,
        "dice": {"es": "Secciones gruesas, encaje grande a la vista, nada fino ni pulido.",
                 "en": "Thick sections, big visible joinery, nothing fine or polished."},
    },
    "bauhaus": {
        "radio": (0.0, 3.0), "forma": "circulos", "peso": "medio", "patas": "en arco de medio círculo", "canto": "vivo",
        "materiales": ("terciado", "mdf", "acrilico"), "junta": False,
        "dice": {"es": "Círculos y rectas, nada más: cada forma sale de su uso y no lleva ningún adorno.",
                 "en": "Circles and straight lines, nothing else: every shape comes from its use and carries no ornament."},
    },
    "minimalista": {
        "radio": (1.0, 4.0), "forma": "rectas", "peso": "liviano", "patas": "tableros enteros, al ras", "canto": "recto",
        "materiales": ("mdf", "terciado", "acrilico"), "junta": False,
        "dice": {"es": "Lo menos posible: pocas piezas, planos lisos, cantos rectos y ningún encaje a la vista.",
                 "en": "As little as possible: few parts, plain flat faces, straight edges and no joint on show."},
    },
    "organico": {
        "radio": (20.0, 60.0), "forma": "libre", "peso": "medio", "patas": "en curva continua", "canto": "redondeado",
        "materiales": ("terciado", "nativa", "mdf"), "junta": False,
        "dice": {"es": "Curvas libres, como una piedra de río: ningún lado recto donde puede ir una curva.",
                 "en": "Free curves, like a river stone: no straight side where a curve can go."},
    },
    "parametrico": {
        "radio": (3.0, 15.0), "forma": "costillas", "peso": "liviano", "patas": "las mismas costillas, sin piezas aparte", "canto": "vivo",
        "materiales": ("terciado", "mdf", "acrilico"), "junta": True,
        "dice": {"es": "El volumen se arma con costillas que se cruzan en rejilla: se ve a través, y el perfil de las costillas dibuja la forma.",
                 "en": "The volume is built from ribs that cross in a grid: you can see through it, and the profile of the ribs draws the shape."},
    },
    "infantil": {
        "radio": (15.0, 40.0), "forma": "sin-puntas", "peso": "macizo", "patas": "anchas y redondeadas", "canto": "redondeado",
        "materiales": ("terciado", "pino", "nativa"), "junta": False,
        "dice": {"es": "Todo redondeado: ninguna punta ni canto vivo, formas simples y estables.",
                 "en": "Everything rounded: no point and no sharp edge, simple and stable shapes."},
    },
    "retro": {
        "radio": (0.0, 4.0), "forma": "angulos", "peso": "medio", "patas": "en cuña", "canto": "chaflán",
        "materiales": ("mdf", "terciado", "acrilico"), "junta": False,
        "dice": {"es": "Años 80: ángulos marcados y biseles grandes, siluetas en cuña, diagonales y ninguna curva.",
                 "en": "The 80s: bold angles and big bevels, wedge outlines, diagonals and no curves."},
    },
}

#: Lo que la forma y el peso de un estilo le piden a un diseño, dicho para la IA. Las claves son las de ui/motor/muestras.js →
#: rasgos, que es de donde sale la muestra que la persona ve al elegir: lo que se le pide a la IA es lo que se vio.
FORMAS_ESTILO = {
    "curvas": "lo que puede ser redondo va redondo (una cubierta, una pantalla, una base)",
    "rectas": "líneas rectas, con la esquina apenas suavizada",
    "vivas": "esquinas vivas, sin redondear",
    "chaflan": "esquinas cortadas en diagonal (chaflán), no redondas",
    "escalon": "esquinas en escalones, siempre simétricas",
    "circulos": "solo círculos, medios círculos y rectas (lo que puede ser redondo es un círculo entero, y lo recto queda con la esquina viva)",
    "libre": "curvas libres y continuas en todo borde que queda a la vista, sin esquinas marcadas",
    "costillas": ("el volumen se arma con costillas planas y paralelas, cruzadas en ángulo recto con otras (en rejilla) y con aire "
                  "entre ellas, y el perfil de las costillas dibuja la forma"),
    "sin-puntas": "todo redondeado, sin ninguna punta ni esquina viva en ninguna pieza, tampoco en las aberturas",
    "angulos": "ángulos marcados y biseles grandes (diagonales), sin curvas",
}
PESOS_ESTILO = {
    "liviano": "liviano (piezas angostas y aire entre ellas, nada macizo)",
    "medio": "medio (ni fino ni macizo)",
    "macizo": "macizo (piezas anchas, con el peso a la vista)",
}


def estilo_en_palabras(ident, tipo=None):
    """Las propiedades de un estilo en una frase para la IA: medidas y reglas, no adjetivos. Con el tipo de objeto, las
    patas van solo si a ese tipo le tocan (APOYO_ESTILO); sin tipo (la lista de todos los estilos), «si los lleva»."""
    p = ESTILOS[ident]
    apoyo = APOYO_ESTILO.get(tipo)
    patas = (f"patas o apoyos, si los lleva: {p['patas']}; " if not tipo else f"patas: {p['patas']}; " if apoyo == "patas"
             else f"patas o apoyos: {p['patas']}; " if apoyo else "")
    return (f"esquinas de {_corto(p['radio'][0])} a {_corto(p['radio'][1])} mm de radio; formas: {FORMAS_ESTILO[p['forma']]}; "
            f"peso a la vista: {PESOS_ESTILO[p['peso']]}; {patas}canto {p['canto']}; "
            f"el encaje {'se ve a propósito' if p['junta'] else 'no se ve'}")


# Lo que una router corta. El PVC espumado NO se corta con láser (suelta gases): es la ventaja de la fresa.
MATERIALES = ("mdf", "terciado", "pino", "nativa", "acrilico", "pvc", "policarbonato", "aluminio-compuesto")

# Con o sin tornillos, con o sin clavos. Cada unión sabe cómo modificar las piezas que toca (ui/uniones.js).
UNIONES = ("caja-y-espiga", "cola-de-milano", "encaje-a-presion", "ranura-y-lengueta",
           "tarugo", "tornillo", "clavo", "cuna", "pegado")

# Lo que el proyecto lleva y la CNC NO corta: perfiles de metal y palos de madera. Cada forma, con las medidas de su sección
# en orden (el largo va aparte). Es la misma lista de ui/motor/cuerpos.js → FORMAS, y pruebas/test_app.py revisa que no se
# separen: con ella se dibuja la barra y con ella se revisa que pase por su agujero.
FORMAS_EXTRA = {
    "barra-redonda": ("diametro",),
    "tubo-redondo": ("diametro", "pared"),
    "tubo-cuadrado": ("lado", "pared"),
    "pletina": ("ancho", "espesor"),
    "angulo": ("lado", "espesor"),
    "varilla-roscada": ("diametro",),
    "palo-redondo": ("diametro",),
    "liston": ("ancho", "alto"),
    "tablero": ("ancho", "espesor"),
}
#: Entre cuánto y cuánto mide la sección de un extra, en mm. Un tablero es lo que se compra cortado a medida porque no cabe
#: en la máquina y no puede llevar juntas (la cancha de un taca taca grande): su ancho y su espesor tienen su propio rango.
MEDIDAS_EXTRA = (0.5, 300)
MEDIDAS_TABLERO = ((50, 1500), (2, 40))
# De qué puede ser, y en qué formas viene ese material.
MATERIALES_EXTRA = {
    "acero": ("barra-redonda", "tubo-redondo", "tubo-cuadrado", "pletina", "angulo", "varilla-roscada"),
    "aluminio": ("barra-redonda", "tubo-redondo", "tubo-cuadrado", "pletina", "angulo"),
    "bronce": ("barra-redonda", "tubo-redondo", "pletina"),
    "madera": ("palo-redondo", "liston", "tablero"),
}
# Cómo llega un extra a su largo: «mano» (la persona lo corta, con sierra o esmeril) o «entero» (va del largo que ya tiene).
# No existe «cnc», y no es un olvido: una router de madera no corta fierro, y un palo redondo no se sujeta plano en la mesa.
# Por eso un extra no puede traer operaciones: lo que no está en el formato no llega a la máquina.
CORTES_EXTRA = ("mano", "entero")
MAX_EXTRAS = 20

# Cómo se resuelve una esquina viva por dentro. Una fresa es REDONDA: una caja dibujada cuadrada sale con las cuatro esquinas
# redondeadas del radio de la fresa, y entonces una espiga cuadrada no entra. El alivio saca ese material de más:
#   hueso-de-perro: un círculo del diámetro de la fresa en el vértice, mordiendo hacia la diagonal. El clásico.
#   ratonera:       el mismo círculo pero corrido a un lado, cuando el hueso de perro se vería desde afuera.
#   en-t:           se alarga la caja en el sentido de la espiga; no se ve y no debilita el canto.
#   ninguno:        la esquina queda redondeada a propósito, porque ahí no entra ninguna pieza.
# `ui/motor/fresas.js` bloquea una operación con esquinas vivas que no declare su alivio: es el error que no se ve en el dibujo
# y aparece cuando la pieza ya está cortada y no entra.
ALIVIOS = ("hueso-de-perro", "ratonera", "en-t", "ninguno")

# Dos medidas que se le dicen a la IA y que revisa ui/motor/armable.js (A.BORDE y A.COMO_CAJA). pruebas/test_app.py revisa
# que digan lo mismo en los dos lados.
#: Cuánto material tiene que quedar entre un hueco y el borde de su pieza, en mm.
BORDE_HUECO = 2.0
#: Un hueco sin operación propia cuyo ancho difiere del grueso del material en esto o menos tiene forma de caja, en mm.
COMO_CAJA = 1.0

# Operaciones de maquinado: el tipo y, por campo, su rango (mín, máx) o la lista de valores que acepta.
# profundidad y pasada en mm; pasada es cuánto baja la fresa en cada vuelta.
OPERACIONES = {
    "contorno":   {"profundidad": (0.1, 60), "pasada": (0.1, 20), "lado": ("fuera", "dentro", "encima"),
                   "puentes": (0, 12), "rampa": (0, 60), "alivio": ALIVIOS},
    "cajera":     {"profundidad": (0.1, 60), "pasada": (0.1, 20), "solape": (0.1, 0.9), "alivio": ALIVIOS},
    "ranura":     {"profundidad": (0.1, 60), "pasada": (0.1, 20), "alivio": ALIVIOS},
    "taladro":    {"profundidad": (0.1, 60)},
    "grabado":    {"profundidad": (0.1, 5), "pasada": (0.1, 5)},
    "avellanado": {"profundidad": (0.1, 20)},
    "v-carve":    {"profundidad": (0.1, 20), "pasada": (0.1, 10)},
}
# Las operaciones que necesitan un recorrido propio, además del contorno de la pieza.
CON_RUTA = ("cajera", "ranura")
CON_PUNTOS = ("taladro", "avellanado")

# Los adornos: la capa creativa de una pieza. Un «calado» la atraviesa; un «grabado» se dibuja en su cara de arriba, sin
# atravesarla. NO son huecos: a un hueco le llega la espiga de otra pieza, a un adorno no le llega nada, y por eso se revisan
# aparte (ui/motor/adornos.js: que no toquen el borde ni un encaje, que la fresa pueda hacerlos y que la pieza siga aguantando).
# Cada motivo es una forma que el motor sabe dibujar con estos números. El valor es el rango de `n` (pétalos, puntas, rayos)
# o None si el motivo no lo lleva. «libre» trae su propio contorno, en las coordenadas de la pieza.
MOTIVOS = {
    "flor": (4, 10), "estrella": (4, 10), "sol": (8, 16), "circulo": None, "corazon": None, "hoja": None, "gota": None,
    "luna": None, "rombo": None, "hexagono": None, "libre": None,
}
MODOS_ADORNO = ("calado", "grabado")
ADORNO = {"tamano": (6.0, 800.0), "giro": (-360.0, 360.0), "profundidad": (0.2, 5.0)}
MAX_ADORNOS = 60

# Los componentes comprados: lo que el proyecto lleva y se compra hecho (un botón, un ventilador, un parlante). La receta dice
# cuál y dónde va su centro; el recorte lo dibuja ui/motor/adornos.js con estas medidas, y se corta como un calado. Cada
# medida salió de la hoja de datos del fabricante (AGENTS.md, «Componentes comprados», dice de cuál y qué quedó fuera): un
# componente sin una medida comprobada no entra a esta lista.
#   recorte: el diámetro del agujero, en mm.
#   caras: si el recorte es un círculo cortado por cuatro lados rectos, la distancia entre dos lados opuestos.
#   tablero: el tablero más grueso en que el componente se sujeta.
#   dice: lo que es, para el pedido.
COMPONENTES = {
    "boton-30": {"recorte": 30.0, "tablero": TABLERO_BOTON, "dice": "un botón arcade de 30 mm"},
    "boton-24": {"recorte": 24.0, "tablero": TABLERO_BOTON, "dice": "un botón arcade de 24 mm"},
    "ventilador-80": {"recorte": 90.0, "caras": 78.5, "dice": "un ventilador de 80 mm"},
    "ventilador-120": {"recorte": 126.0, "caras": 117.0, "dice": "un ventilador de 120 mm"},
    "parlante-visaton-fr10": {"recorte": 100.0, "dice": "un parlante Visaton FR 10, de 10 cm"},
    "parlante-visaton-frs8": {"recorte": 73.0, "dice": "un parlante Visaton FRS 8, de 8 cm"},
}
MAX_COMPONENTES = 40

# Comandos de contorno y cuántos números lleva cada uno. Es el subconjunto de SVG que la fresa sabe seguir.
COMANDOS = {"M": 2, "L": 2, "C": 6, "Q": 4, "A": 7, "Z": 0}

MM = (-5000.0, 5000.0)          # ninguna pieza de una router pasa de 5 metros
MAX_PIEZAS = 200
MAX_OPERACIONES = 40
MAX_PUNTOS = 4000               # por contorno
MAX_HUECOS = 60
MAX_PASOS = 60
MAX_PARAMETROS = 24
MAX_ETIQUETAS = 12
ID = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
# El id de una fresa es «familia-diámetro», y el diámetro puede traer decimal: 1/8" y 1/4" son 3,175 y 6,35 mm, y son los dos
# vástagos de casi toda fresa de router. La familia tiene que EXISTIR: con un patrón suelto, «laser-100» pasaba el formato y la
# receta llegaba nombrando una fresa que no existe. La lista es la misma de ui/motor/fresas.js → FAMILIAS, y pruebas/test_app.py
# revisa que las dos digan lo mismo.
FAMILIAS_FRESA = ("recta", "espiral-arriba", "espiral-abajo", "compresion", "o-flute", "ball", "v", "grabador",
                  "broca", "avellanador")
FRESA = re.compile("(" + "|".join(FAMILIAS_FRESA) + r")-\d+(\.\d+)?")
NOMBRE = re.compile(r"[a-z][a-z0-9_]*")
RAROS = re.compile(r"[<>{}\\`\x00-\x1f\x7f  ]")


def _textos(o, maximo):
    """{"es": "…", "en": "…"}: «es» obligatorio, claves ISO, sin caracteres raros y con tope de largo."""
    return (isinstance(o, dict) and o and isinstance(o.get("es"), str)
            and all(isinstance(k, str) and re.fullmatch(r"[a-z]{2}(-[A-Z]{2})?", k)
                    and isinstance(v, str) and 0 < len(v) <= maximo and not RAROS.search(v)
                    for k, v in o.items()))


def _numero(x, rango):
    """Un número de verdad dentro del rango. True y False son int en Python: no pasan."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    if x != x or x in (float("inf"), float("-inf")):        # NaN e infinitos
        return False
    return rango[0] <= x <= rango[1]


def _punto(p):
    return isinstance(p, list) and len(p) == 2 and all(_numero(c, MM) for c in p)


def _contorno(c, donde, e):
    """Lista de comandos cerrada: empieza en M, termina en Z, cada comando con sus números."""
    if not isinstance(c, list) or not (2 <= len(c) <= MAX_PUNTOS):
        e.append(f"{donde}: contorno")
        return
    for i, cm in enumerate(c):
        if not isinstance(cm, list) or not cm or not isinstance(cm[0], str) or cm[0] not in COMANDOS:
            e.append(f"{donde}: comando {i}")
            return
        if len(cm) - 1 != COMANDOS[cm[0]] or not all(_numero(n, MM) for n in cm[1:]):
            e.append(f"{donde}: comando {i} ({cm[0]})")
            return
        if (i == 0) != (cm[0] == "M"):
            e.append(f"{donde}: comando {i} ({cm[0]}): el contorno empieza con M y solo ahí")
            return
    if c[-1][0] != "Z":
        e.append(f"{donde}: el contorno no cierra (le falta Z)")


def _operacion(o, donde, e):
    if not isinstance(o, dict):
        e.append(f"{donde}: no es un objeto")
        return
    tipo = o.get("tipo")
    if tipo not in OPERACIONES:
        e.append(f"{donde}: tipo")
        return
    campos = OPERACIONES[tipo]
    extra = {"ruta"} if tipo in CON_RUTA else {"puntos"} if tipo in CON_PUNTOS else set()
    permitidos = {"tipo", "fresa"} | set(campos) | extra
    for k in o:
        if k not in permitidos:
            e.append(f"{donde}: campo que no corresponde a «{tipo}»: {k}")
    if not isinstance(o.get("fresa"), str) or not re.fullmatch(FRESA, o.get("fresa") or "") or len(o["fresa"]) > 60:
        e.append(f"{donde}: fresa")
    for campo, regla in campos.items():
        if campo not in o:
            continue                                    # cada operación trae lo que necesita; el host pone el resto
        v = o[campo]
        if isinstance(regla, tuple) and regla and isinstance(regla[0], str):
            if v not in regla:
                e.append(f"{donde}: {campo}")
        elif not _numero(v, regla):
            e.append(f"{donde}: {campo}")
    if "profundidad" in campos and "profundidad" not in o:
        e.append(f"{donde}: falta profundidad")
    if tipo in CON_RUTA:
        r = o.get("ruta")
        if not isinstance(r, list) or not (2 <= len(r) <= MAX_PUNTOS) or not all(_punto(p) for p in r):
            e.append(f"{donde}: ruta")
    if tipo in CON_PUNTOS:
        p = o.get("puntos")
        if not isinstance(p, list) or not (1 <= len(p) <= MAX_PUNTOS) or not all(_punto(q) for q in p):
            e.append(f"{donde}: puntos")


def _pieza(p, donde, e, vistos):
    if not isinstance(p, dict):
        e.append(f"{donde}: no es un objeto")
        return
    for k in p:
        if k not in {"id", "cantidad", "material", "contorno", "huecos", "operaciones", "adornos", "componentes"}:
            e.append(f"{donde}: campo desconocido: {k}")
    pid = p.get("id")
    if not isinstance(pid, str) or not re.fullmatch(ID, pid) or len(pid) > 60:
        e.append(f"{donde}: id")
    elif pid in vistos:
        e.append(f"{donde}: id repetido: {pid}")
    else:
        vistos.add(pid)
    if not _numero(p.get("cantidad"), (1, 200)) or int(p["cantidad"]) != p["cantidad"]:
        e.append(f"{donde}: cantidad")
    _contorno(p.get("contorno"), donde, e)
    h = p.get("huecos")
    if h is not None:
        if not isinstance(h, list) or len(h) > MAX_HUECOS:
            e.append(f"{donde}: huecos")
        else:
            for i, c in enumerate(h):
                _contorno(c, f"{donde} → hueco {i}", e)
    ops = p.get("operaciones")
    if not isinstance(ops, list) or not (1 <= len(ops) <= MAX_OPERACIONES):
        e.append(f"{donde}: operaciones")
    else:
        for i, o in enumerate(ops):
            _operacion(o, f"{donde} → operación {i}", e)
    ad = p.get("adornos")
    if ad is not None:
        if not isinstance(ad, list) or len(ad) > MAX_ADORNOS:
            e.append(f"{donde}: adornos")
        else:
            for i, a in enumerate(ad):
                _adorno(a, f"{donde} → adorno {i}", e)
    cs = p.get("componentes")
    if cs is not None:
        if not isinstance(cs, list) or len(cs) > MAX_COMPONENTES:
            e.append(f"{donde}: componentes")
        else:
            for i, c in enumerate(cs):
                _componente(c, f"{donde} → componente {i}", e)


def _componente(c, donde, e):
    """Un componente comprado: cuál es y dónde va su centro. Aquí no hay ninguna medida: el recorte lo dibuja el motor."""
    if not isinstance(c, dict):
        e.append(f"{donde}: no es un objeto")
        return
    for k in c:
        if k not in {"componente", "x", "y"}:
            e.append(f"{donde}: campo desconocido: {k}")
    if not isinstance(c.get("componente"), str) or c["componente"] not in COMPONENTES:
        e.append(f"{donde}: componente")
    if not _numero(c.get("x"), MM) or not _numero(c.get("y"), MM):
        e.append(f"{donde}: posición")


def _adorno(a, donde, e):
    """Un adorno: qué motivo, si atraviesa o se graba, dónde va y de qué tamaño. Sin fresa: la elige el motor."""
    if not isinstance(a, dict):
        e.append(f"{donde}: no es un objeto")
        return
    for k in a:
        if k not in {"motivo", "modo", "x", "y", "tamano", "giro", "n", "profundidad", "contorno"}:
            e.append(f"{donde}: campo desconocido: {k}")
    motivo = a.get("motivo")
    if not isinstance(motivo, str) or motivo not in MOTIVOS:
        e.append(f"{donde}: motivo")
        return
    modo = a.get("modo")
    if not isinstance(modo, str) or modo not in MODOS_ADORNO:
        e.append(f"{donde}: modo")
    if "profundidad" in a and (modo != "grabado" or not _numero(a["profundidad"], ADORNO["profundidad"])):
        e.append(f"{donde}: profundidad")
    if motivo == "libre":
        # Su forma es su contorno, ya en el lugar: no lleva centro, tamaño ni giro.
        for k in ("x", "y", "tamano", "giro", "n"):
            if k in a:
                e.append(f"{donde}: {k}")
        _contorno(a.get("contorno"), donde, e)
        return
    if "contorno" in a:
        e.append(f"{donde}: contorno")
    if not _numero(a.get("x"), MM) or not _numero(a.get("y"), MM):
        e.append(f"{donde}: posición")
    if not _numero(a.get("tamano"), ADORNO["tamano"]):
        e.append(f"{donde}: tamano")
    if "giro" in a and not _numero(a["giro"], ADORNO["giro"]):
        e.append(f"{donde}: giro")
    rango = MOTIVOS[motivo]
    if "n" in a and (rango is None or not _numero(a["n"], rango) or int(a["n"]) != a["n"]):
        e.append(f"{donde}: n")


def medidas_extra(forma, m):
    """¿Las medidas de la sección de un extra de esa forma están completas y en su rango?"""
    if forma not in FORMAS_EXTRA or not isinstance(m, list) or len(m) != len(FORMAS_EXTRA[forma]):
        return False
    rangos = MEDIDAS_TABLERO if forma == "tablero" else (MEDIDAS_EXTRA,) * len(m)
    return all(_numero(v, r) for v, r in zip(m, rangos))


def _empalmes(em, categoria, piezas):
    """Las piezas largas que la app partió en dos: cada una con sus dos partes y su cubrejunta, que son piezas de la receta.
    Aquí se revisa que el dato esté bien escrito. Que las partes calcen y que la cubrejunta tape la junta lo mide
    ui/motor/empalmes.js (Em.revisar), como todo lo que es geometría."""
    if not isinstance(em, list) or not 1 <= len(em) <= MAX_EMPALMES:
        return ["empalmes"]
    if categoria not in EMPALMAN:
        return [f"empalmes: solo en {', '.join(EMPALMAN)}"]
    e, usadas = [], set()
    for i, x in enumerate(em):
        donde = f"empalmes[{i}]"
        if not isinstance(x, dict) or set(x) != {"pieza", "partes", "cubrejunta", "eje", "en", "cara"}:
            e.append(f"{donde}: campos")
            continue
        suyas = [*x["partes"], x["cubrejunta"]] if isinstance(x["partes"], list) else []
        if len(suyas) != 3 or not all(isinstance(y, str) and y in piezas for y in suyas) or len(set(suyas)) != 3 \
                or usadas & set(suyas):
            e.append(f"{donde}: partes y cubrejunta (tres piezas distintas de la receta, de un solo empalme)")
        else:
            usadas |= set(suyas)
        if not isinstance(x["pieza"], str) or not re.fullmatch(ID, x["pieza"]) or len(x["pieza"]) > 60 or x["pieza"] in piezas:
            e.append(f"{donde}: pieza (el id de la pieza entera, que ya no va en «piezas»)")
        if x["eje"] not in ("x", "y") or not _numero(x["en"], MM) or x["cara"] not in ("dentro", "fuera"):
            e.append(f"{donde}: eje, en o cara")
    return e


def _extra(x, donde, e, vistos):
    """Un extra: su forma, de qué es, las medidas de su sección, su largo y cómo se corta. True si se puede contar."""
    if not isinstance(x, dict):
        e.append(f"{donde}: no es un objeto")
        return False
    antes = len(e)
    for k in x:
        if k not in {"id", "forma", "material", "medidas", "largo", "cantidad", "corte", "nota"}:
            e.append(f"{donde}: campo desconocido: {k}")
    xid = x.get("id")
    if not isinstance(xid, str) or not re.fullmatch(ID, xid) or len(xid) > 60:
        e.append(f"{donde}: id")
    elif xid in vistos:
        e.append(f"{donde}: id repetido: {xid}")
    else:
        vistos.add(xid)
    forma, material = x.get("forma"), x.get("material")
    if not isinstance(forma, str) or forma not in FORMAS_EXTRA:
        e.append(f"{donde}: forma")
    elif not isinstance(material, str) or material not in MATERIALES_EXTRA:
        e.append(f"{donde}: material")
    elif forma not in MATERIALES_EXTRA[material]:
        e.append(f"{donde}: «{forma}» no viene en {material}")
    else:
        m = x.get("medidas")
        if not medidas_extra(forma, m):
            e.append(f"{donde}: medidas ({', '.join(FORMAS_EXTRA[forma])})")
        elif forma in ("tubo-redondo", "tubo-cuadrado") and m[1] * 2 >= m[0]:
            e.append(f"{donde}: la pared del tubo no deja hueco")
        elif forma == "angulo" and m[1] >= m[0]:
            e.append(f"{donde}: el espesor del ángulo es mayor que su lado")
    if not _numero(x.get("largo"), (1, 5000)):
        e.append(f"{donde}: largo")
    ok_cantidad = _numero(x.get("cantidad"), (1, 50)) and int(x["cantidad"]) == x["cantidad"]
    if not ok_cantidad:
        e.append(f"{donde}: cantidad")
    if x.get("corte") not in CORTES_EXTRA:
        e.append(f"{donde}: corte (uno de {', '.join(CORTES_EXTRA)})")
    if x.get("nota") is not None and not _textos(x.get("nota"), 200):
        e.append(f"{donde}: nota")
    return len(e) == antes


def validar(r):
    """Lista de problemas (vacía si la receta sirve). Nunca lanza: una receta rara es una receta mala."""
    if not isinstance(r, dict):
        return ["no es un objeto"]
    e = [f"campo desconocido: {k}" for k in r if k not in CAMPOS]

    if r.get("formato") not in FORMATOS_LEIDOS or isinstance(r.get("formato"), bool):
        e.append("formato")
    if not isinstance(r.get("id"), str) or not re.fullmatch(ID, r.get("id") or "") or len(r["id"]) > 60:
        e.append("id")
    # Una receta del formato 1 se valida con los valores que tenía ese formato: lo que ya está en disco no se vuelve inválido.
    if r.get("categoria") not in (CATEGORIAS_1 if r.get("formato") == 1 else CATEGORIAS):
        e.append("categoria")
    if r.get("estilo") is not None and r.get("estilo") not in ESTILOS:
        e.append("estilo")
    if not _textos(r.get("nombre"), 80):
        e.append("nombre")
    if not _textos(r.get("descripcion"), 200):
        e.append("descripcion")

    _material(r.get("material"), "material", e)
    otros = r.get("materiales")
    if otros is not None:
        if not isinstance(otros, dict) or not (1 <= len(otros) <= MAX_MATERIALES):
            e.append("materiales")
            otros = None
        else:
            for k, m in otros.items():
                if not isinstance(k, str) or not re.fullmatch(ID, k) or len(k) > 40:
                    e.append("materiales: clave")
                else:
                    _material(m, f"materiales.{k}", e)

    if r.get("union") not in UNIONES:
        e.append("union")

    p = r.get("parametros")
    if not isinstance(p, dict) or len(p) > MAX_PARAMETROS:
        e.append("parametros")
    else:
        for k, v in p.items():
            if not isinstance(k, str) or not re.fullmatch(NOMBRE, k) or len(k) > 40 or not _numero(v, MM):
                e.append(f"parametros.{k if isinstance(k, str) else '?'}")

    piezas = r.get("piezas")
    ids = set()
    if not isinstance(piezas, list) or not (1 <= len(piezas) <= MAX_PIEZAS):
        e.append("piezas")
    else:
        for i, x in enumerate(piezas):
            _pieza(x, f"piezas[{i}]", e, ids)

    cuantas = {}
    if isinstance(piezas, list):
        for x in piezas:
            if isinstance(x, dict) and isinstance(x.get("id"), str) and _numero(x.get("cantidad"), (1, 200)):
                cuantas[x["id"]] = int(x["cantidad"])

    # El material de cada pieza: una clave de «materiales», o nada (va en «material»).
    usadas = set()
    if isinstance(piezas, list):
        for i, x in enumerate(piezas):
            if not isinstance(x, dict) or "material" not in x:
                continue
            if not isinstance(otros, dict) or x["material"] not in otros:
                e.append(f"piezas[{i}]: material")
            else:
                usadas.add(x["material"])
    if isinstance(otros, dict) and otros:
        for k in otros:
            if isinstance(k, str) and k not in usadas:
                e.append(f"materiales.{k}: ninguna pieza va en este material")
        vistos_m = set()
        for m in [r.get("material"), *otros.values()]:
            if isinstance(m, dict) and isinstance(m.get("tipo"), str) and _numero(m.get("grueso"), (0.5, 100)):
                par = (m["tipo"], round(float(m["grueso"]), 2))
                if par in vistos_m:
                    e.append(f"materiales: {par[0]} de {par[1]:g} mm está dos veces")
                vistos_m.add(par)
        if r.get("union") in MISMO_GRUESO and len({g for _, g in vistos_m}) > 1:
            e.append("union: la cola de milano une piezas del mismo grueso")

    # Lo que no corta la CNC. Comparte los ids con las piezas, porque el ensamble y el armado los nombran igual.
    extras = r.get("extras")
    if extras is not None:
        if not isinstance(extras, list) or len(extras) > MAX_EXTRAS:
            e.append("extras")
        else:
            for i, x in enumerate(extras):
                if _extra(x, f"extras[{i}]", e, ids):
                    cuantas[x["id"]] = int(x["cantidad"])

    ens = r.get("ensamble")
    if not isinstance(ens, list) or not (1 <= len(ens) <= MAX_PIEZAS * 4):
        e.append("ensamble")
    else:
        puestas = set()
        for i, x in enumerate(ens):
            donde = f"ensamble[{i}]"
            if not isinstance(x, dict) or set(x) - {"pieza", "copia", "pos", "rot", "explota"}:
                e.append(f"{donde}: campos")
                continue
            if x.get("pieza") not in cuantas:
                e.append(f"{donde}: pieza desconocida: {x.get('pieza')}")
            elif not _numero(x.get("copia"), (0, 199)) or int(x["copia"]) != x["copia"] \
                    or x["copia"] >= cuantas[x["pieza"]]:
                e.append(f"{donde}: copia")
            else:
                clave = (x["pieza"], int(x["copia"]))
                if clave in puestas:
                    e.append(f"{donde}: esa copia ya estaba puesta")
                puestas.add(clave)
            for campo, rango in (("pos", MM), ("rot", (-360.0, 360.0)), ("explota", MM)):
                v = x.get(campo)
                if campo == "explota" and v is None:
                    continue                             # sin explota, la pieza se queda en su sitio
                if not isinstance(v, list) or len(v) != 3 or not all(_numero(c, rango) for c in v):
                    e.append(f"{donde}: {campo}")
        if not e and cuantas:
            faltan = sum(cuantas.values()) - len(puestas)
            if faltan == 1:
                e.append("ensamble: falta una copia por poner")
            elif faltan:
                e.append(f"ensamble: faltan {faltan} copias por poner")

    arm = r.get("armado")
    if arm is not None:
        if not isinstance(arm, list) or len(arm) > MAX_PASOS:
            e.append("armado")
        else:
            for i, x in enumerate(arm):
                donde = f"armado[{i}]"
                if not isinstance(x, dict) or set(x) - {"paso", "texto", "piezas"}:
                    e.append(f"{donde}: campos")
                    continue
                if not _numero(x.get("paso"), (1, MAX_PASOS)) or int(x["paso"]) != x["paso"]:
                    e.append(f"{donde}: paso")
                if not _textos(x.get("texto"), 300):
                    e.append(f"{donde}: texto")
                pz = x.get("piezas")
                if pz is not None and (not isinstance(pz, list) or len(pz) > MAX_PIEZAS
                                       or not all(y in cuantas for y in pz)):
                    e.append(f"{donde}: piezas")

    a = r.get("autor")
    if a is not None and (not isinstance(a, str) or not (0 < len(a) <= 60) or RAROS.search(a)):
        e.append("autor")
    # Un repuesto: para qué es (texto de la persona, con lista blanca y tope por dato) y cómo calza.
    em = r.get("empalmes")
    if em is not None:
        e.extend(_empalmes(em, r.get("categoria"), {p.get("id") for p in r.get("piezas") or [] if isinstance(p, dict)
                                                    and isinstance(p.get("id"), str)}))
    pa = r.get("para")
    if pa is not None and not (isinstance(pa, dict) and pa and all(
            k in PARA and isinstance(v, str) and 0 < len(v) <= PARA[k] and not RAROS.search(v) for k, v in pa.items())):
        e.append("para")
    aj = r.get("ajuste")
    if aj is not None and not (isinstance(aj, dict) and set(aj) <= {"tipo", "holgura"} and isinstance(aj.get("tipo"), str)
                               and aj["tipo"] in AJUSTES and ("holgura" not in aj or _numero(aj["holgura"], HOLGURA))):
        e.append("ajuste")
    rp = r.get("replica")
    if rp is not None and not (
            isinstance(rp, dict) and set(rp) <= {"de", "medidas"} and isinstance(rp.get("de"), str)
            and 0 < len(rp["de"]) <= REPLICA_DE and not RAROS.search(rp["de"]) and isinstance(rp.get("medidas", {}), dict)
            and all(k in REPLICA_MEDIDAS and _numero(v, REPLICA_RANGO) for k, v in rp.get("medidas", {}).items())):
        e.append("replica")
    ad = r.get("adaptaciones")
    if ad is not None and not (isinstance(ad, list) and 1 <= len(ad) <= MAX_ADAPTACIONES and all(
            isinstance(x, dict) and set(x) == set(ADAPTACION)
            and all(isinstance(x[k], str) and 0 < len(x[k].strip()) and len(x[k]) <= n and not RAROS.search(x[k])
                    for k, n in ADAPTACION.items()) for x in ad)):
        e.append("adaptaciones")
    et = r.get("etiquetas")
    if et is not None and (not isinstance(et, list) or len(et) > MAX_ETIQUETAS
                           or not all(isinstance(x, str) and re.fullmatch(ID, x) and len(x) <= 40 for x in et)):
        e.append("etiquetas")

    return e


def _material(m, donde, e):
    """Un material: tipo, grueso y plancha. El de «material» y cada uno de «materiales» se validan igual."""
    if not isinstance(m, dict) or set(m) - {"tipo", "grueso", "plancha"}:
        e.append(donde)
        return
    if m.get("tipo") not in MATERIALES:
        e.append(f"{donde}.tipo")
    if not _numero(m.get("grueso"), (0.5, 100)):
        e.append(f"{donde}.grueso")
    pl = m.get("plancha")
    if not isinstance(pl, list) or len(pl) != 2 or not all(_numero(x, (10, 5000)) for x in pl):
        e.append(f"{donde}.plancha")


def materiales(r):
    """Los materiales de una receta ya validada, el de arriba primero: [{clave, tipo, grueso, plancha}]. El de arriba
    tiene la clave "". Es lo mismo que G.materiales en ui/motor/geometria.js."""
    ms = [{"clave": "", **(r.get("material") or {})}]
    for k, m in (r.get("materiales") or {}).items():
        ms.append({"clave": k, **m})
    return ms


def clave_de(tipo, grueso):
    """La clave de un material en «materiales»: el tipo y el grueso, con guion por punto («acrilico-5», «mdf-5-5»). La
    misma de claveDe en ui/app.js."""
    return f"{tipo}-{float(grueso):g}".replace(".", "-")


def material_de(r, pieza):
    """El material de una pieza (su dict o su id): el de su clave, o el de arriba. Lo mismo que G.materialDe."""
    if isinstance(pieza, str):
        pieza = next((p for p in r.get("piezas") or [] if isinstance(p, dict) and p.get("id") == pieza), None)
    clave = pieza.get("material") if isinstance(pieza, dict) else None
    otros = r.get("materiales") or {}
    if isinstance(clave, str) and clave in otros:
        return {"clave": clave, **otros[clave]}
    return {"clave": "", **(r.get("material") or {})}


def migrar(r):
    """Sube una receta del formato 1 al de ahora. Devuelve una copia; una receta que ya está al día se devuelve igual.

    Del 1 al 2: «categoria» pasó de ser la familia a ser el tipo de objeto. Lo que no se puede saber del JSON viejo no se
    inventa: una «categoria: mueble» queda en «mueble», que es un tipo válido y, a propósito, el que menos peso supone.
    """
    if not isinstance(r, dict) or r.get("formato") == FORMATO:
        return r
    n = dict(r)
    if n.get("formato") == 1:
        n["formato"] = 2
        if n.get("categoria") not in CATEGORIAS:
            n["categoria"] = "decoracion"
    return n


def estilo_de(id):
    """Las propiedades de un estilo, o None. Para la ficha del proyecto y para el pedido a la IA."""
    return ESTILOS.get(id)


def validar_receta(r):
    """El nombre que usa app.json → catalogo.tipos.recetas.funcion."""
    return validar(r)


# ── Las lecciones: en qué fallan los diseños, y la regla que se le recuerda a la IA ──
# Cada rechazo de un motor de la interfaz es de una clase, con un id fijo (ui/motor/lecciones.js: L.LECCIONES). Cuando un
# diseño no pasa, la app anota qué lecciones fallaron; en el pedido siguiente van las que más fallan, con esta regla. Los ids
# son los mismos en los dos lados (pruebas/test_app.py lo revisa). Cada regla es una orden que se puede cumplir mirando la
# receta, con los mismos números que revisa el motor.
#: La separación que la app deja entre la fresa y un encaje (ui/motor/fresas.js: F.HOLGURA_ENCAJE), en mm.
HOLGURA_ENCAJE = 0.5
#: El largo de un puente (ui/motor/corte.js: C.PUENTE.largo) y la fresa más ancha que entra en la máquina
#: (ui/motor/fresas.js: F.MAQUINA.diametroMax), en mm. Un contorno más corto que cuatro veces su suma no deja dos puentes.
PUENTE_LARGO, FRESA_MAX = 8, 6.35
CONTORNO_MINIMO = math.ceil(4 * (PUENTE_LARGO + FRESA_MAX))
#: Alto dividido por el lado más corto de la base: más que esto, lo que se para solo se da vuelta (ui/motor/resiste.js:
#: R.VUELCO.bloquea). Lo que cuelga no se revisa: no se para en nada.
VUELCO = 5
CUELGAN = tuple(t for t, p in TIPOS.items() if p["cuelga"])
LECCIONES = {
    "fresa": "La fresa y la pasada de cada operación son las que eligió la app. No pongas otra.",
    "caja-sin-fresa": "Una caja que atraviesa una pieza mide de ancho el grueso de la pieza que entra. La fresa que la corta "
                      f"es {HOLGURA_ENCAJE:g} mm más angosta que eso y tiene que cortar de largo todo el grueso de la pieza "
                      "que la recibe. Por eso una pieza delgada no entra en una caja pasante de una gruesa: en terciado de "
                      "15 mm entra un acrílico de 4 mm o más, no uno de 3. Engruesa la pieza que entra o usa otra unión.",
    "esquina": "Un rincón interior es un ángulo recto (la app le pone el alivio) o una curva de radio mayor que el radio de la "
               "fresa. Una entrada o muesca del contorno mide de ancho el diámetro de la fresa más "
               f"{HOLGURA_ENCAJE:g} mm, o más.",
    "fresa-no-entra": f"Ningún hueco, ranura ni calado es más angosto que el diámetro de la fresa más {HOLGURA_ENCAJE:g} mm.",
    "contorno-malo": "Cada contorno, hueco y adorno libre es una sola figura cerrada de 3 puntos o más: empieza con M, "
                     "termina con Z y no se cruza consigo misma.",
    "pieza-grande": "Ninguna pieza mide más que la plancha ni más que lo que dice la superficie de corte. Una pieza larga se "
                    "parte en dos que se unen.",
    "hueco-borde": f"Cada hueco queda entero dentro de su pieza, a {BORDE_HUECO:g} mm o más del borde. Una muesca que llega al "
                   "borde va dibujada en el contorno, no en «huecos».",
    "huecos-se-pisan": "Dos huecos de una misma pieza no se tocan ni se montan.",
    "corte-en-macizo": "La «ruta» de una cajera o ranura que atraviesa cae entera dentro de UN hueco dibujado en «huecos». Los "
                       "puntos de un taladro caen dentro de la pieza.",
    "mismo-lugar": "En «ensamble» dos copias nunca quedan en el mismo lugar: revisa «pos» y «rot» de cada una.",
    "caja-sin-espiga": "Todo hueco con cajera o ranura propia, y todo hueco sin operación que mide de ancho el grueso del "
                       f"material (con {COMO_CAJA:g} mm de diferencia), es una caja: tiene que recibir la espiga de otra pieza "
                       "o un extra, puesta ahí por «ensamble». Una ventana o una manilla va de otro ancho y sin operación.",
    "extra-no-pasa": "El agujero por donde pasa un extra (barra, tubo, listón) mide lo mismo que su sección, o un poco más.",
    "armado": "Los pasos de «armado» van numerados 1, 2, 3… y, si algún paso nombra piezas, entre todos nombran TODAS las "
              "piezas y todos los extras, con su id exacto.",
    "no-aguanta": "El tablero que recibe el peso no tiene una luz larga sin apoyo: acorta la luz, ponle un faldón de canto por "
                  "debajo o sube el grueso. Los calados no lo cortan de lado a lado.",
    "se-vuelca": f"Lo que se para solo en el suelo o en una mesa no mide de alto más de {VUELCO} veces el lado más corto de "
                 "lo que toca el suelo: ensancha la base o ponle patas más abiertas.",
    "hondo": "Lo que atraviesa baja justo el grueso del material. Lo que no atraviesa (una ranura, un grabado) baja menos que "
             "el grueso.",
    "operacion-rara": "Cada pieza lleva UNA operación de contorno con lado «fuera». Además solo van cajera, ranura, taladro y "
                      "avellanado. Lo grabado va como adorno, no como operación.",
    "puentes": f"Cada contorno lleva 2 puentes o más. Una pieza con menos de {CONTORNO_MINIMO} mm de contorno en total no se "
               "puede sujetar: hazla más grande o déjala unida a otra.",
    "adorno": "Un adorno queda dentro de su pieza y lejos del borde, de los encajes y de otro adorno. Un calado no deja nada "
              "suelto adentro, y si tiene puntas finas va grabado, no calado.",
    "no-alcanza": "Con lo que hay en el taller: todas las piezas caben en esas tablas con su separación, y cada extra existe "
                  "con esa forma, ese material, esas medidas y ese largo. Si no alcanza, el diseño se achica.",
    "no-se-parte": f"Solo en {' y '.join(EMPALMAN)}: una pieza más larga que la superficie de corte va dibujada entera, y la app "
                   f"la parte en dos cerca de su mitad. En los {FRANJA_EMPALME} mm alrededor de su mitad, sus dos lados largos "
                   "van rectos y no hay huecos, cajas, calados, adornos ni componentes. Va en material de "
                   f"{EMPALME['grueso'][0]} a {EMPALME['grueso'][1]} mm.",
    "empalme": "Las dos partes de una pieza partida y su cubrejunta las pone la app, y las anota en «empalmes». No las muevas, "
               "no cambies el canto recto donde se juntan y no cambies «empalmes».",
}
#: Cuántas lecciones se le recuerdan a la IA en un pedido, y lo más que cuenta una. Lo mismo que ui/motor/lecciones.js.
LECCIONES_CUANTAS = 5
LECCIONES_TOPE = 9999


def aprendido(texto):
    """Lo que la app anotó («caja-sin-espiga:3,hueco-borde:1»), como {id: veces}. Lo que no es una lección conocida se bota:
    llega desde la interfaz, así que se trata como dato de afuera."""
    c = {}
    if not isinstance(texto, str) or len(texto) > 700:
        return c
    for par in texto.split(","):
        m = re.fullmatch(r"([a-z-]{1,24}):([0-9]{1,4})", par.strip())
        if m and m.group(1) in LECCIONES and int(m.group(2)) >= 1:
            c[m.group(1)] = min(LECCIONES_TOPE, int(m.group(2)))
    return c


def lecciones_que_van(cuentas):
    """Las reglas propias que van en el pedido: las LECCIONES_CUANTAS que más han fallado, de la que más a la que menos."""
    orden = list(LECCIONES)
    return sorted((i for i in orden if cuentas.get(i, 0) >= 1), key=lambda i: (-cuentas[i], orden.index(i)))[:LECCIONES_CUANTAS]


def lecciones_en_palabras(cuentas, de_todos=()):
    """Las reglas que más han fallado, listas para el pedido. [] si no hay nada que decir.

    Primero las propias (`cuentas`). Después las `de_todos`: las que más fallan en los diseños de la comunidad
    (bin/aprendizaje_formato.py → mas_fallan), sin repetir y solo las que esta app conoce. De la comunidad llega CUÁL regla
    decir, nunca su texto: el texto es siempre el de LECCIONES, con los números de los motores."""
    ids = lecciones_que_van(cuentas or {})
    otros = [i for i in dict.fromkeys(de_todos or ()) if i in LECCIONES and i not in ids]
    ls = []
    if ids:
        ls += ["ANTES DE RESPONDER, REVISA ESTO. Son las reglas en que más han fallado los diseños anteriores (las anotó la app):",
               *[f"  {n}. {LECCIONES[i]}" for n, i in enumerate(ids, 1)]]
    if otros:
        ls += [("Y estas son las reglas en que más fallan los diseños de otras personas que usan la app:" if ids else
                "ANTES DE RESPONDER, REVISA ESTO. Son las reglas en que más fallan los diseños de otras personas que usan la app:"),
               *[f"  {n}. {LECCIONES[i]}" for n, i in enumerate(otros, len(ids) + 1)]]
    return ls


def contrato():
    """El formato en palabras, para ponerlo en el pedido a la IA.

    Se arma con las MISMAS constantes que valida `validar`: si se agrega un material, una unión o una operación, lo que la IA lee
    cambia solo. Un texto escrito a mano se separaría del validador al primer cambio, y la IA empezaría a proponer cosas que la
    app rechaza sin saber por qué.
    """
    ops = []
    for tipo, campos in OPERACIONES.items():
        partes = []
        for campo, regla in campos.items():
            if isinstance(regla, tuple) and regla and isinstance(regla[0], str):
                partes.append(f"{campo}: uno de {', '.join(regla)}")
            else:
                partes.append(f"{campo}: de {_corto(regla[0])} a {_corto(regla[1])}")
        if tipo in CON_RUTA:
            partes.append("ruta: lista de puntos [x, y] (obligatoria)")
        if tipo in CON_PUNTOS:
            partes.append("puntos: lista de puntos [x, y] (obligatoria)")
        ops.append(f"  - {tipo}: " + "; ".join(partes))
    comandos = ", ".join(f"{k} ({v} números)" for k, v in COMANDOS.items())
    return f"""Una receta es un objeto JSON con estos campos y nada más: {', '.join(sorted(CAMPOS))}.

  formato: {FORMATO} (siempre este número).
  id: minúsculas, números y guiones, hasta 60 caracteres. Ejemplo: "repisa-flotante".
  categoria: el tipo de objeto, una de {', '.join(CATEGORIAS)}. No es solo para buscarlo: de aquí
             sale cuánto peso tiene que aguantar, así que un asiento va como uno de {', '.join(SECCIONES['asientos'])}.
             {repuesto_en_el_pedido()}
  estilo: opcional, uno de {', '.join(sorted(ESTILOS))}. Si lo eliges, respeta sus propiedades:
{_estilos_en_palabras()}
  nombre: {{"es": "…", "en": "…"}}, hasta 80 caracteres. «es» es obligatorio.
  descripcion: {{"es": "…", "en": "…"}}, hasta 200 caracteres.
  material: {{"tipo": uno de {', '.join(MATERIALES)}, "grueso": de 0,5 a 100 mm,
              "plancha": [ancho, largo] en mm, de 10 a 5000}}.
  materiales: opcional, solo si el proyecto lleva piezas de otro material o de otro grueso (la base de terciado y el cuerpo
              de acrílico). {{"<clave>": {{"tipo", "grueso", "plancha"}}, …}}, de 1 a {MAX_MATERIALES}, cada uno como «material».
              La clave va en minúsculas y guiones, con el tipo y el grueso: "acrilico-5". Dos materiales del mismo tipo y
              el mismo grueso son uno solo, y cada uno lo usa por lo menos una pieza.
  union: una de {', '.join(UNIONES)}.
  parametros: las medidas que la persona puede mover, en milímetros. Nombres en minúsculas sin tildes
              (ancho, alto, fondo, largo…), hasta {MAX_PARAMETROS}.
  piezas: de 1 a {MAX_PIEZAS}. Cada una:
    id (minúsculas y guiones), cantidad (1 a 200, cuántas se cortan iguales),
    material: opcional, la clave de «materiales» de esta pieza. Sin «material», la pieza va en el de arriba. El grueso de
              una pieza es el de su material.
    contorno: lista de comandos tipo SVG, en milímetros, vista desde arriba. Empieza con M y solo ahí,
              termina con ["Z"]. Comandos: {comandos}.
    huecos: lista de contornos cerrados que se vacían dentro de la pieza (hasta {MAX_HUECOS}). Opcional.
    operaciones: de 1 a {MAX_OPERACIONES}, cada una con "tipo", "fresa" (un id como recta-6, recta-3,
                 broca-4, v-60) y sus campos:
{chr(10).join(ops)}
    adornos: opcional, hasta {MAX_ADORNOS}. La capa creativa: formas que se calan o se graban en la pieza y que NO son
             parte de un encaje. Solo si la persona pide un adorno. Cada uno:
             {{"motivo": uno de {', '.join(m for m in MOTIVOS if m != 'libre')}, "modo": "calado" (atraviesa la pieza) o
               "grabado" (se dibuja en la cara de arriba), "x" e "y": el centro, en las coordenadas del contorno de la pieza,
               "tamano": el diámetro del círculo donde cabe, de {_corto(ADORNO['tamano'][0])} a {_corto(ADORNO['tamano'][1])} mm,
               "giro": grados (opcional), "n": cuántos pétalos, puntas o rayos (opcional; {_motivos_con_n()})}}.
             Para una forma que no está en la lista: {{"motivo": "libre", "modo": …, "contorno": comandos como los de un hueco}}.
             Un adorno no lleva «fresa» ni operaciones: las pone la app.
    componentes: opcional, hasta {MAX_COMPONENTES}. Lo que la pieza lleva y se compra hecho. Tú dices cuál y dónde; el recorte
             lo dibuja la app con la medida del fabricante. Cada uno: {{"componente": id, "x" e "y": el centro del recorte, en
             las coordenadas del contorno de la pieza}}. Los que hay:
{_componentes_en_palabras()}
             No dibujes ese recorte como hueco ni como adorno, y no le pongas operaciones. Un recorte sigue las reglas de un
             adorno calado. Los agujeros de sus tornillos no van en la receta: los hace la persona con taladro. Para un
             componente que no está en la lista, deja una abertura (un hueco) con la medida que diga la persona.
  ensamble: dónde va cada copia de cada pieza, una entrada por copia (si cantidad es 2, van copia 0 y 1).
            {{"pieza": id, "copia": 0, "pos": [x, y, z] en mm, "rot": [x, y, z] en grados,
              "explota": [x, y, z] en mm: hacia dónde se separa en la vista explosionada}}.
  armado: los pasos, en palabras de persona. {{"paso": 1, "texto": {{"es": "…"}}, "piezas": [ids]}}. Hasta {MAX_PASOS}.
  extras: opcional. Lo que el proyecto lleva y la CNC NO corta: una barra, un tubo, un listón. Hasta {MAX_EXTRAS}. Cada uno:
    id (minúsculas y guiones, distinto de los ids de las piezas),
    forma y medidas de su sección en mm, en este orden:
{_formas_en_palabras()}
    Un «tablero» es solo para lo que no cabe en la máquina y no puede llevar juntas: se compra cortado a medida.
    material: {'; '.join(f"{m} (viene en {', '.join(fs)})" for m, fs in MATERIALES_EXTRA.items())}.
    largo en mm, cantidad (1 a 50), y corte: "mano" (la persona lo corta a ese largo con sierra o esmeril)
    o "entero" (va del largo que ya tiene, sin cortarlo).
    Se pone en «ensamble» igual que una pieza, con su id y una entrada por copia. Su sección queda centrada en «pos» y su largo
    crece hacia +z: para acostarlo a lo largo de x, "rot": [0, 90, 0]; a lo largo de y, "rot": [-90, 0, 0].
    Un extra NUNCA lleva operaciones: la máquina no lo toca.
  autor, etiquetas: opcionales.
  para y ajuste: opcionales, solo en un repuesto: para qué es y cómo calza. No los escribas: los pone la app con lo que
            dijo la persona.
  replica: opcional, solo en una réplica: qué copia y las medidas del original. No lo escribas: lo pone la app.
  empalmes: opcional, solo en {' y '.join(EMPALMAN)}: las piezas largas que la app partió en dos, cada una con sus dos partes
            y su cubrejunta. No lo escribas: lo pone la app. Si la receta que corriges lo trae, déjalo igual.
  adaptaciones: opcional, solo en una réplica: lo que cambió del original, hasta {MAX_ADAPTACIONES}. Cada una:
            {{"original": "…", "queda": "…", "porque": "…"}}, en frases cortas de una línea (hasta {ADAPTACION["original"]},
            {ADAPTACION["queda"]} y {ADAPTACION["porque"]} letras).

Reglas que la app revisa y que hacen que una receta se rechace entera:
  · Todo en milímetros reales. Ninguna medida pasa de 5000 mm.
  · Cada contorno cierra con ["Z"] y encierra área: nada de líneas sueltas.
  · Cada hueco cae DENTRO del contorno de su pieza, a {_corto(BORDE_HUECO)} mm o más del borde, y no se pisa con otro hueco.
    Una muesca que llega al borde no es un hueco: va dibujada en el contorno.
  · Un adorno cae DENTRO de su pieza, a 6 mm o más del borde, de los huecos, de los encajes y de otro adorno, y es
    una sola forma cerrada: nada adentro de un calado (se cae). Un calado tiene que dejar entrar la fresa: en formas
    chicas o con puntas finas, se rechaza.
  · Ninguna pieza es más grande que la plancha.
  · Cada copia declarada en «cantidad» aparece en «ensamble», ni una de más ni una de menos.
  · Las piezas tienen que encajar de verdad: cada caja o ranura recibe la espiga o lengüeta de otra pieza,
    con la rotación y la posición del ensamble puestas. Una caja que no recibe nada es un error.
  · Una caja es un hueco con su propia operación de cajera o ranura: la «ruta» de la operación cae adentro del hueco.
    Una abertura que no es un encaje (el ojo de un aro, una ventana, una manilla) es un hueco SIN operación propia:
    no espera ninguna espiga y la app la corta sola, con la fresa del contorno. Ojo: un hueco sin operación que mide de
    ancho lo mismo que el grueso del material (con {_corto(COMO_CAJA)} mm de diferencia o menos) se revisa igual como caja.
  · Cada pieza lleva UNA operación de contorno con lado «fuera»: es la que la recorta. No hace falta otro contorno para
    las aberturas. Solo si quieres otra fresa para ellas, agrega un contorno con lado «dentro». No uses «encima».
  · El ancho de una ranura o una caja es el grueso de la pieza que entra, para que entre: con varios materiales, el de
    esa pieza, no el de la que la recibe. Una caja atraviesa el grueso de la pieza que la recibe, y una espiga mide de
    largo eso mismo.
  · Una caja que atraviesa una pieza la corta una fresa {_corto(HOLGURA_ENCAJE)} mm más angosta que la pieza que entra, que
    tiene que cortar de largo todo el grueso de la que la recibe, más 1 mm. Por eso una pieza delgada no entra en una caja
    pasante de una gruesa: en terciado de 15 mm entra un acrílico de 4 mm o más, no uno de 3.
  · {', '.join(MISMO_GRUESO)} une piezas del mismo grueso: con esa unión el proyecto es de un solo grueso.
  · Las esquinas internas de un encaje necesitan alivio (hueso de perro): una fresa redonda no hace una
    esquina en ángulo recto.
  · Si un extra cruza una pieza, esa pieza lleva un hueco con la forma de su sección, de su misma medida o hasta 0,3 mm más
    grande, y el extra pasa de verdad por ahí. Un hueco más chico que el extra se rechaza.
  · Si el armado nombra piezas en sus pasos, las nombra todas, extras incluidos.
  · Lo que se para solo en el suelo o en una mesa no mide de alto más de {VUELCO} veces el lado más corto de lo que toca
    el suelo: se da vuelta. No vale para lo que cuelga de la pared o del techo ({', '.join(CUELGAN)}).
  · Una receta es SOLO datos: nunca código, rutas de archivo, órdenes ni código G."""


def _motivos_con_n():
    """Qué motivos llevan `n` y entre cuánto y cuánto. Sale de MOTIVOS."""
    return ", ".join(f"{m} de {r[0]} a {r[1]}" for m, r in MOTIVOS.items() if r)


def _formas_en_palabras():
    """Las formas de los extras y sus medidas, para el pedido a la IA. Sale de FORMAS_EXTRA."""
    return chr(10).join(f"      - {f}: [{', '.join(ms)}]" for f, ms in FORMAS_EXTRA.items())


def _estilos_en_palabras():
    """Los estilos y sus propiedades, para el pedido a la IA. Sale de ESTILOS, así que no se separa de lo que valida."""
    ls = []
    for id, p in sorted(ESTILOS.items()):
        ls.append(f"    - {id}: {estilo_en_palabras(id)}; en {', '.join(p['materiales'])}. {p['dice']['es']}")
    return chr(10).join(ls)


def _componentes_en_palabras():
    """Cada componente comprado, con su recorte y sus números, como va al pedido."""
    ls = []
    for k, c in COMPONENTES.items():
        forma = (f"un círculo de {_corto(c['recorte'])} mm cortado por cuatro lados rectos, a {_corto(c['caras'])} mm entre lados opuestos"
                 if "caras" in c else f"un agujero redondo de {_corto(c['recorte'])} mm")
        tablero = f" Se sujeta en un tablero de {_corto(c['tablero'])} mm o menos." if "tablero" in c else ""
        ls.append(f"               {k}: {c['dice']}. Su recorte es {forma}.{tablero}")
    return "\n".join(ls)


def _corto(x):
    """Un número como se lee: 0,1 en vez de 0.1; 60 en vez de 60.0."""
    return (f"{x:g}").replace(".", ",")
