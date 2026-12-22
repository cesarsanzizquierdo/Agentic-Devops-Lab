"""Sonda: vigila el servicio y apunta la hora exacta en que cae y en que se recupera.

    python herramientas/sonda.py --url http://localhost:8001 --salida sonda_ronda1.log

Cada --intervalo segundos (10 por defecto) consulta /salud y una ruta funcional (--ruta, por
defecto /expedientes/EST-0001). El servicio esta SANO si las dos responden 200 y CAIDO si no.
Solo escribe al arrancar y cuando el estado cambia, con la hora UTC: de esas lineas sale el MTTR.

    2026-12-28T10:00:00+00:00 SANO
    2026-12-28T10:02:11+00:00 CAIDO /expedientes/EST-0001 -> 500
    2026-12-28T10:09:43+00:00 SANO

Se para con Ctrl+C.
"""
from __future__ import annotations

import argparse
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
# Lanzado como "python herramientas/sonda.py", Python solo ve herramientas/.
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from herramientas.desplegar import comprobar_url

SIN_RESPUESTA = "sin respuesta"


def codigo_de(url: str) -> int | str:
    """El codigo HTTP de la URL, o "sin respuesta" si el servicio no contesta en 5 segundos."""
    try:
        # bandit B310: la URL base ya paso por comprobar_url al arrancar la sonda.
        with urllib.request.urlopen(url, timeout=5) as respuesta:  # nosec B310
            return respuesta.status
    except urllib.error.HTTPError as error:
        return error.code
    except OSError:
        return SIN_RESPUESTA


def estado_de(respuestas: dict) -> str:
    """SANO si todas las rutas responden 200; si no, CAIDO con las que fallan y su codigo."""
    fallos = []
    for ruta, codigo in respuestas.items():
        if codigo != 200:
            fallos.append("%s -> %s" % (ruta, codigo))
    if not fallos:
        return "SANO"
    return "CAIDO " + ", ".join(fallos)


def vigilar(url: str, rutas: list, intervalo: float, salida: Path, consultar=codigo_de,
            dormir=time.sleep, vueltas: int | None = None) -> None:
    """Consulta las rutas cada intervalo y escribe una linea cada vez que cambia el estado.

    `vueltas` limita las consultas en los tests; sin el, vigila hasta Ctrl+C.
    """
    anterior = None
    vuelta = 0
    while vueltas is None or vuelta < vueltas:
        respuestas = {}
        for ruta in rutas:
            respuestas[ruta] = consultar(url.rstrip("/") + ruta)
        estado = estado_de(respuestas)
        if estado != anterior:
            linea = "%s %s" % (datetime.now(timezone.utc).isoformat(timespec="seconds"), estado)
            print(linea, flush=True)
            with open(salida, "a", encoding="utf-8") as fichero:
                fichero.write(linea + "\n")
            anterior = estado
        vuelta += 1
        if vueltas is None or vuelta < vueltas:
            dormir(intervalo)


def principal(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Vigila el servicio y apunta cuando cae y se recupera.")
    parser.add_argument("--url", required=True, help="URL base del servicio")
    parser.add_argument("--ruta", default="/expedientes/EST-0001", help="ruta funcional a vigilar")
    parser.add_argument("--intervalo", type=float, default=10, help="segundos entre consultas")
    parser.add_argument("--salida", default="sonda.log", help="fichero donde se apuntan los cambios")
    args = parser.parse_args(argv)

    try:
        comprobar_url(args.url)
    except ValueError as error:
        print("ERROR: %s" % error)
        return 1
    print("vigilando %s cada %s s (Ctrl+C para parar)" % (args.url, args.intervalo))
    try:
        vigilar(args.url, ["/salud", args.ruta], args.intervalo, Path(args.salida))
    except KeyboardInterrupt:
        print("sonda parada")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
