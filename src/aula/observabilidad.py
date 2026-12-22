"""Observabilidad basica del servicio: una linea de log JSON por peticion y metricas en memoria.

Sin dependencias nuevas: logging y contadores de la biblioteca estandar. Render guarda todo lo
que el servicio escribe en stdout, asi que los logs se consultan en su panel. Las metricas viven
en la memoria del proceso y se reinician con cada despliegue o reinicio.

    {"hora": "2026-12-22T10:02:11+00:00", "metodo": "GET", "ruta": "/expedientes/{estudiante_id}",
     "codigo": 500, "ms": 12.4, "peticion": "a1b2c3d4"}
"""
from __future__ import annotations

import json
import logging
import sys
import time
import uuid
from datetime import datetime, timezone

logger = logging.getLogger("aula")

# Por ruta: peticiones, errores 5xx y milisegundos acumulados.
METRICAS: dict[str, dict] = {}

# Las peticiones a rutas que no existen se cuentan juntas: si cada path abriera su propia entrada,
# los bots que prueban rutas al azar en una URL publica harian crecer las metricas sin limite.
SIN_RUTA = "(sin ruta)"


def configurar_logs() -> None:
    """El logger "aula" escribe cada mensaje tal cual en stdout, una linea por mensaje.

    Si ya tiene un handler (por ejemplo, al recargar el modulo), no anade otro, para no
    duplicar lineas. No propaga al logger raiz para no salir dos veces en los logs de uvicorn.
    """
    if logger.handlers:
        return
    manejador = logging.StreamHandler(sys.stdout)
    manejador.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(manejador)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def linea_de_peticion(metodo: str, ruta: str, codigo: int, ms: float, peticion: str) -> str:
    """La linea de log de una peticion, en JSON."""
    datos = {
        "hora": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "metodo": metodo,
        "ruta": ruta,
        "codigo": codigo,
        "ms": round(ms, 1),
        "peticion": peticion,
    }
    return json.dumps(datos, ensure_ascii=False)


def registrar(ruta: str, codigo: int, ms: float) -> None:
    """Suma una peticion a los contadores de su ruta."""
    if ruta not in METRICAS:
        METRICAS[ruta] = {"peticiones": 0, "errores_5xx": 0, "ms_total": 0.0}
    contadores = METRICAS[ruta]
    contadores["peticiones"] += 1
    if codigo >= 500:
        contadores["errores_5xx"] += 1
    contadores["ms_total"] += ms


def resumen() -> dict:
    """Totales y, por ruta, peticiones, errores 5xx y latencia media en milisegundos."""
    rutas = {}
    total_peticiones = 0
    total_errores = 0
    for ruta in sorted(METRICAS):
        contadores = METRICAS[ruta]
        peticiones = contadores["peticiones"]
        latencia_media = contadores["ms_total"] / peticiones
        rutas[ruta] = {
            "peticiones": peticiones,
            "errores_5xx": contadores["errores_5xx"],
            "latencia_media_ms": round(latencia_media, 1),
        }
        total_peticiones += peticiones
        total_errores += contadores["errores_5xx"]
    return {"peticiones": total_peticiones, "errores_5xx": total_errores, "rutas": rutas}


def plantilla_de(request) -> str | None:
    """La plantilla de la ruta (/expedientes/{estudiante_id}), o None si no existe esa ruta.

    Con la plantilla, las metricas no abren una entrada por cada estudiante consultado.
    """
    ruta = request.scope.get("route")
    if ruta is None:
        return None
    return ruta.path


def anotar(request, codigo: int, inicio: float, peticion: str) -> None:
    """Registra la peticion en las metricas y escribe su linea de log.

    Una ruta que no existe se cuenta en las metricas como SIN_RUTA, pero el log guarda su path,
    que es lo que hace falta para investigarla.
    """
    ms = (time.perf_counter() - inicio) * 1000
    plantilla = plantilla_de(request)
    if plantilla is None:
        registrar(SIN_RUTA, codigo, ms)
        ruta_del_log = request.url.path
    else:
        registrar(plantilla, codigo, ms)
        ruta_del_log = plantilla
    logger.info(linea_de_peticion(request.method, ruta_del_log, codigo, ms, peticion))


async def middleware(request, call_next):
    """Mide cada peticion, la anota y anade la cabecera X-Peticion para poder buscarla en los logs.

    Si el endpoint lanza una excepcion, la anota como un 500 y la relanza: FastAPI responde el
    500 y uvicorn escribe la traza del error.
    """
    peticion = uuid.uuid4().hex[:8]
    inicio = time.perf_counter()
    try:
        respuesta = await call_next(request)
    except Exception:
        anotar(request, 500, inicio, peticion)
        raise
    anotar(request, respuesta.status_code, inicio, peticion)
    respuesta.headers["X-Peticion"] = peticion
    return respuesta
