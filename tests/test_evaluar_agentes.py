"""Tests de herramientas/evaluar_agentes.py: versiones, hashes y resultado de cada evaluacion.

No ejecutan las evaluaciones reales: pytest y el evaluador de conformidad se sustituyen por una
salida fija. Los tests de cada agente ya estan en la suite y el conjunto dorado no esta en git.
"""
import hashlib
import json
import subprocess

import pytest

from agentes.conformidad import evaluar as evaluador_conformidad
from herramientas import evaluar_agentes


def usar_carpeta_de_informes(monkeypatch, carpeta):
    monkeypatch.setattr(evaluar_agentes, "CARPETA_INFORMES", carpeta)


def simular_pytest(monkeypatch, codigo, ultima_linea):
    """Sustituye la ejecucion de pytest por una que termina con `ultima_linea`."""
    def ejecutar(orden, **opciones):
        salida = "....\n" + ultima_linea + "\n"
        return subprocess.CompletedProcess(orden, codigo, stdout=salida, stderr="")
    monkeypatch.setattr(evaluar_agentes.subprocess, "run", ejecutar)


def simular_conjunto_dorado(monkeypatch, precision, recall):
    """Sustituye la medicion del conjunto dorado de conformidad por un resultado fijo."""
    def ejecutar(directorio):
        return {"casos": 15, "precision": precision, "recall": recall, "f1": 0.0,
                "matriz": {}, "detalle": []}
    monkeypatch.setattr(evaluador_conformidad, "ejecutar", ejecutar)


def test_los_ficheros_de_cada_agente_existen():
    for nombre, datos in evaluar_agentes.AGENTES.items():
        for ruta in datos["ficheros"]:
            assert (evaluar_agentes.RAIZ / ruta).is_file(), "%s: %s" % (nombre, ruta)


def test_la_primera_evaluacion_de_un_agente_es_la_v1(tmp_path, monkeypatch):
    usar_carpeta_de_informes(monkeypatch, tmp_path)
    assert evaluar_agentes.siguiente_version("triaje") == 1


def test_la_version_sigue_la_numeracion_de_la_carpeta(tmp_path, monkeypatch):
    usar_carpeta_de_informes(monkeypatch, tmp_path)
    carpeta = tmp_path / "triaje"
    carpeta.mkdir()
    (carpeta / "evaluacion_v1.json").write_text("{}", encoding="utf-8")
    (carpeta / "evaluacion_v2.json").write_text("{}", encoding="utf-8")

    assert evaluar_agentes.siguiente_version("triaje") == 3


def test_conformidad_empieza_en_v2_porque_v0_y_v1_son_de_s4a(tmp_path, monkeypatch):
    usar_carpeta_de_informes(monkeypatch, tmp_path)
    assert evaluar_agentes.siguiente_version("conformidad") == 2


def test_guardar_escribe_en_la_carpeta_del_agente_con_su_version(tmp_path, monkeypatch):
    usar_carpeta_de_informes(monkeypatch, tmp_path)

    ruta = evaluar_agentes.guardar("triaje", {"agente": "triaje-pipeline", "fecha": "2026-12-10"})

    assert ruta == tmp_path / "triaje" / "evaluacion_v1.json"
    informe = json.loads(ruta.read_text(encoding="utf-8"))
    assert informe["version_evaluacion"] == "v1"
    assert informe["fecha"] == "2026-12-10"


def test_si_pasan_sus_tests_supera_y_guarda_el_hash_de_cada_fichero(monkeypatch):
    simular_pytest(monkeypatch, 0, "11 passed in 2.00s")

    informe = evaluar_agentes.evaluar("triaje")

    assert informe["supera"] is True
    assert informe["resultado"]["tests_pasados"] == 11
    ruta = "agentes/triaje/agente.py"
    contenido = (evaluar_agentes.RAIZ / ruta).read_bytes()
    assert informe["hashes"][ruta] == hashlib.sha256(contenido).hexdigest()
    assert list(informe["hashes"]) == evaluar_agentes.AGENTES["triaje"]["ficheros"]


@pytest.mark.parametrize("precision, recall, supera", [
    (0.80, 0.85, True),    # justo en los umbrales de S4a
    (0.79, 1.00, False),   # la precision no llega
    (1.00, 0.84, False),   # el recall no llega
])
def test_conformidad_supera_solo_con_los_umbrales_de_s4a(monkeypatch, precision, recall, supera):
    simular_conjunto_dorado(monkeypatch, precision, recall)

    informe = evaluar_agentes.evaluar("conformidad")

    assert informe["supera"] is supera
    assert informe["resultado"]["recall"] == recall


def test_si_falla_un_test_el_agente_no_supera_y_sale_con_1(monkeypatch, capsys):
    simular_pytest(monkeypatch, 1, "1 failed, 10 passed in 2.00s")

    informe = evaluar_agentes.evaluar("triaje")
    codigo = evaluar_agentes.principal(["--agente", "triaje"])

    assert informe["supera"] is False
    assert informe["resultado"]["tests_fallados"] == 1
    assert codigo == 1
    assert "NO SUPERA" in capsys.readouterr().out


def test_sin_guardar_no_escribe_ningun_informe(tmp_path, monkeypatch):
    usar_carpeta_de_informes(monkeypatch, tmp_path)
    simular_pytest(monkeypatch, 0, "11 passed in 2.00s")

    evaluar_agentes.principal(["--agente", "triaje"])

    assert list(tmp_path.iterdir()) == []
