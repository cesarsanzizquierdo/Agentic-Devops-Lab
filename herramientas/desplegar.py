"""Despliega en Render una imagen ya publicada y espera a que el servicio la ejecute.

Lo usan dos workflows: ci.yml tras cada merge a main, con el sha del commit, y revertir.yml a
mano, con el sha de una version anterior que funcionaba (labs/S7-despliegue/reversion.md).

    python herramientas/desplegar.py --version <sha completo del commit>

Lee del entorno de GitHub "produccion":
  RENDER_DEPLOY_HOOK  la deploy hook del servicio. Es un secret: nunca se imprime.
  AULA_URL            la URL publica del servicio.

1. Pide a Render que despliegue ghcr.io/cesarsanzizquierdo/agentic-devops-lab:<sha>.
2. Consulta /salud cada 10 s hasta que devuelve ese sha (prueba de humo). El plan gratuito
   tarda alrededor de un minuto en despertar, asi que espera hasta 10 minutos.

Sale con 0 si la version queda desplegada y con 1 si no.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

IMAGEN = "ghcr.io/cesarsanzizquierdo/agentic-devops-lab"
INTENTOS = 60
ESPERA_SEGUNDOS = 10


def es_sha(version: str) -> bool:
    """Las imagenes se publican con el sha completo del commit: 40 caracteres hexadecimales."""
    return re.fullmatch(r"[0-9a-f]{40}", version) is not None


def comprobar_url(url: str) -> str:
    """Solo se abren URLs https o http: nunca file:// ni otros esquemas."""
    esquema = urllib.parse.urlparse(url).scheme
    if esquema not in ("https", "http"):
        raise ValueError("esquema no permitido: %r" % esquema)
    return url


def url_de_despliegue(hook: str, imagen: str, version: str) -> str:
    """La deploy hook con el parametro imgURL: la imagen a desplegar, codificada para la URL."""
    imagen_con_tag = "%s:%s" % (imagen, version)
    return hook + "&imgURL=" + urllib.parse.quote(imagen_con_tag, safe="")


# bandit avisa (B310) de que urlopen tambien abre file:// y otros esquemas. Aqui no puede pasar:
# las dos funciones de abajo solo abren URLs que han pasado por comprobar_url.

def pedir_despliegue(url: str) -> None:
    peticion = urllib.request.Request(comprobar_url(url), method="POST")
    with urllib.request.urlopen(peticion, timeout=30):  # nosec B310
        pass


def version_desplegada(url: str) -> str | None:
    """La version que devuelve /salud, o None si el servicio aun no responde."""
    try:
        direccion = comprobar_url(url.rstrip("/") + "/salud")
        with urllib.request.urlopen(direccion, timeout=30) as respuesta:  # nosec B310
            return json.loads(respuesta.read()).get("version")
    except (OSError, ValueError):
        return None


def esperar_version(url: str, version: str, intentos: int = INTENTOS,
                    espera: float = ESPERA_SEGUNDOS, consultar=version_desplegada,
                    dormir=time.sleep) -> bool:
    """Consulta /salud hasta que devuelve la version esperada. False si no llega a tiempo."""
    for intento in range(1, intentos + 1):
        actual = consultar(url)
        print("intento %d/%d: /salud devuelve la version %s" % (intento, intentos, actual))
        if actual == version:
            return True
        if intento < intentos:
            dormir(espera)
    return False


def principal(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Despliega en Render la imagen de un commit.")
    parser.add_argument("--version", required=True, help="sha completo del commit")
    args = parser.parse_args(argv)

    if not es_sha(args.version):
        print("ERROR: --version debe ser el sha completo del commit (40 caracteres)")
        return 1
    hook = os.environ.get("RENDER_DEPLOY_HOOK", "")
    url = os.environ.get("AULA_URL", "")
    if not hook or not url:
        print("ERROR: faltan RENDER_DEPLOY_HOOK o AULA_URL en el entorno")
        return 1

    try:
        pedir_despliegue(url_de_despliegue(hook, IMAGEN, args.version))
    except (OSError, ValueError) as fallo:
        # Solo el tipo y el codigo HTTP: el mensaje completo podria incluir la URL con la clave.
        print("ERROR: Render no acepto el despliegue (%s %s)"
              % (type(fallo).__name__, getattr(fallo, "code", "")))
        return 1
    print("despliegue pedido: %s:%s" % (IMAGEN, args.version))

    if esperar_version(url, args.version):
        print("OK: %s ejecuta la version %s" % (url, args.version))
        return 0
    print("ERROR: /salud no devolvio la version %s a tiempo" % args.version)
    return 1


if __name__ == "__main__":
    # En el CI la salida no es una terminal y Python la guardaria hasta el final: asi cada linea
    # sale en el log del job en cuanto se escribe, con su hora.
    sys.stdout.reconfigure(line_buffering=True)
    sys.exit(principal())
