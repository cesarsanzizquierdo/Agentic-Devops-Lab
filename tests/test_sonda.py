"""Tests de herramientas/sonda.py, sin red: las respuestas del servicio se simulan."""
from herramientas import sonda

RUTAS = ["/salud", "/expedientes/EST-0001"]


def test_el_servicio_esta_sano_si_todas_las_rutas_responden_200():
    assert sonda.estado_de({"/salud": 200, "/expedientes/EST-0001": 200}) == "SANO"


def test_si_una_ruta_falla_esta_caido_y_dice_cual_y_con_que_codigo():
    estado = sonda.estado_de({"/salud": 200, "/expedientes/EST-0001": 500})

    assert estado == "CAIDO /expedientes/EST-0001 -> 500"


def test_si_el_servicio_no_contesta_lo_dice_en_todas_las_rutas():
    estado = sonda.estado_de({"/salud": sonda.SIN_RESPUESTA,
                              "/expedientes/EST-0001": sonda.SIN_RESPUESTA})

    assert estado == "CAIDO /salud -> sin respuesta, /expedientes/EST-0001 -> sin respuesta"


def test_solo_escribe_al_arrancar_y_cuando_cambia_el_estado(tmp_path):
    # Cinco consultas: sano, sano, caido, caido, sano. Las dos rutas por consulta.
    codigos = [200, 200, 200, 200, 200, 500, 200, 500, 200, 200]
    salida = tmp_path / "sonda.log"

    sonda.vigilar("http://localhost:8001", RUTAS, 10, salida,
                  consultar=lambda url: codigos.pop(0), dormir=lambda segundos: None, vueltas=5)

    lineas = salida.read_text(encoding="utf-8").splitlines()
    estados = [linea.split(" ", 1)[1] for linea in lineas]
    assert estados == ["SANO", "CAIDO /expedientes/EST-0001 -> 500", "SANO"]
    assert lineas[0].split(" ")[0].endswith("+00:00")


def test_un_servicio_que_no_escucha_da_sin_respuesta():
    assert sonda.codigo_de("http://127.0.0.1:9/salud") == sonda.SIN_RESPUESTA


def test_no_vigila_urls_que_no_sean_http():
    assert sonda.principal(["--url", "file:///etc"]) == 1
