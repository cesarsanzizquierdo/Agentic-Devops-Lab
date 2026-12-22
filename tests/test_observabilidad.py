"""Pruebas de la observabilidad del servicio: logs por peticion, metricas y version en /salud.

Como en test_api_expediente.py, no se usa TestClient (necesita httpx, que no esta en
requirements.txt): se llaman las funciones y el middleware directamente, con objetos simulados.
"""
import asyncio
import json
from types import SimpleNamespace

import pytest

from aula import observabilidad as obs
from aula.api import app as api


@pytest.fixture(autouse=True)
def metricas_vacias(monkeypatch):
    monkeypatch.setattr(obs, "METRICAS", {})


@pytest.fixture
def lineas_de_log(monkeypatch):
    lineas = []
    monkeypatch.setattr(obs.logger, "info", lineas.append)
    return lineas


def peticion_simulada(path, plantilla=None):
    scope = {}
    if plantilla is not None:
        scope["route"] = SimpleNamespace(path=plantilla)
    return SimpleNamespace(method="GET", scope=scope, url=SimpleNamespace(path=path))


def test_la_linea_de_peticion_es_json_con_sus_campos():
    linea = obs.linea_de_peticion("GET", "/salud", 200, 3.456, "a1b2c3d4")

    datos = json.loads(linea)
    assert datos["metodo"] == "GET"
    assert datos["ruta"] == "/salud"
    assert datos["codigo"] == 200
    assert datos["ms"] == 3.5
    assert datos["peticion"] == "a1b2c3d4"
    assert datos["hora"].endswith("+00:00")


def test_el_resumen_cuenta_peticiones_errores_y_latencia_media_por_ruta():
    obs.registrar("/expedientes/{estudiante_id}", 200, 10.0)
    obs.registrar("/expedientes/{estudiante_id}", 500, 30.0)
    obs.registrar("/salud", 200, 1.0)

    resumen = obs.resumen()

    assert resumen["peticiones"] == 3
    assert resumen["errores_5xx"] == 1
    assert resumen["rutas"]["/expedientes/{estudiante_id}"] == {
        "peticiones": 2, "errores_5xx": 1, "latencia_media_ms": 20.0}
    assert resumen["rutas"]["/salud"]["errores_5xx"] == 0


def test_el_middleware_anota_la_peticion_con_la_plantilla_y_anade_la_cabecera(lineas_de_log):
    peticion = peticion_simulada("/expedientes/EST-0001", "/expedientes/{estudiante_id}")

    async def responder(_):
        return SimpleNamespace(status_code=200, headers={})

    respuesta = asyncio.run(obs.middleware(peticion, responder))

    assert obs.resumen()["rutas"]["/expedientes/{estudiante_id}"]["peticiones"] == 1
    log = json.loads(lineas_de_log[0])
    assert log["ruta"] == "/expedientes/{estudiante_id}"
    assert respuesta.headers["X-Peticion"] == log["peticion"]


def test_si_el_endpoint_falla_el_middleware_anota_un_500_y_relanza_el_error(lineas_de_log):
    peticion = peticion_simulada("/expedientes/EST-0001", "/expedientes/{estudiante_id}")

    async def fallar(_):
        raise ValueError("se esperaban dos decimales")

    with pytest.raises(ValueError):
        asyncio.run(obs.middleware(peticion, fallar))

    assert obs.resumen()["errores_5xx"] == 1
    assert json.loads(lineas_de_log[0])["codigo"] == 500


def test_las_rutas_que_no_existen_se_cuentan_juntas_pero_el_log_guarda_su_path(lineas_de_log):
    async def no_encontrado(_):
        return SimpleNamespace(status_code=404, headers={})

    asyncio.run(obs.middleware(peticion_simulada("/wp-admin"), no_encontrado))
    asyncio.run(obs.middleware(peticion_simulada("/.env"), no_encontrado))

    assert list(obs.resumen()["rutas"]) == [obs.SIN_RUTA]
    assert obs.resumen()["rutas"][obs.SIN_RUTA]["peticiones"] == 2
    assert json.loads(lineas_de_log[0])["ruta"] == "/wp-admin"


def test_configurar_logs_dos_veces_no_duplica_las_lineas():
    obs.configurar_logs()
    manejadores = len(obs.logger.handlers)

    obs.configurar_logs()

    assert len(obs.logger.handlers) == manejadores == 1


def test_salud_devuelve_la_version_desplegada(monkeypatch):
    monkeypatch.setenv("AULA_VERSION", "fd9f7dd")
    assert api.salud()["version"] == "fd9f7dd"

    monkeypatch.delenv("AULA_VERSION")
    assert api.salud()["version"] == "local"


def test_metricas_devuelve_el_resumen_de_las_peticiones():
    obs.registrar("/salud", 200, 2.0)

    assert api.metricas() == obs.resumen()
