"""Tests de herramientas/evidencia_pr.py con resultados de ejemplo en tmp_path."""
import json

import pytest

from herramientas import evidencia_pr

CUERPO_CON_COSTE = "Descripcion\n\n## Coste\n\n- Tokens: 1000\n- Coste equivalente API (USD): 3.00\n"


def escribir_resultados(carpeta, bandit=None, vulnerabilidades=None):
    """Los cuatro ficheros que deja el workflow antes de montar el paquete."""
    (carpeta / "pytest.txt").write_text("....\n264 passed, 1 failed in 21.40s\n", encoding="utf-8")
    (carpeta / "cobertura.json").write_text(json.dumps({"totals": {"percent_covered": 97.68}}),
                                            encoding="utf-8")
    resultados = []
    for severidad in bandit or []:
        resultados.append({"issue_severity": severidad})
    (carpeta / "bandit.json").write_text(json.dumps({"results": resultados}), encoding="utf-8")
    dependencias = [{"name": "fastapi", "version": "1.0", "vulns": []}]
    for nombre, identificadores in (vulnerabilidades or {}).items():
        lista = []
        for identificador in identificadores:
            lista.append({"id": identificador})
        dependencias.append({"name": nombre, "version": "1.0", "vulns": lista})
    (carpeta / "pip-audit.json").write_text(json.dumps({"dependencies": dependencias}),
                                            encoding="utf-8")


def simular_conformidad(monkeypatch, verificados):
    def falsa(cuerpo, base):
        return {"veredicto": "conforme", "spec": "SPEC-002", "verificados": verificados}
    monkeypatch.setattr(evidencia_pr, "resumen_conformidad", falsa)


def test_paquete_completo_con_las_cinco_evidencias(tmp_path, monkeypatch):
    escribir_resultados(tmp_path, bandit=["LOW"])
    simular_conformidad(monkeypatch, ["CA-05", "CA-06"])
    paquete = evidencia_pr.montar(CUERPO_CON_COSTE, "origin/main", tmp_path)
    assert paquete["completitud"] == "5/5"
    assert paquete["tests"] == {"pasados": 264, "fallados": 1}
    assert paquete["cobertura"] == 97.7
    assert paquete["coste_por_criterio_usd"] == 1.5
    texto = evidencia_pr.markdown(paquete)
    assert "| Coste por criterio verificado | 1.50 USD |" in texto
    assert "| Seguridad de las dependencias (pip-audit) | ninguna vulnerabilidad conocida |" in texto


def test_sin_resultados_ni_coste_lo_dice_y_baja_la_completitud(tmp_path, monkeypatch):
    simular_conformidad(monkeypatch, ["CA-05"])
    paquete = evidencia_pr.montar("Descripcion sin bloque de coste", "origin/main", tmp_path)
    assert paquete["completitud"] == "1/5"
    texto = evidencia_pr.markdown(paquete)
    assert "| Tests | no disponible |" in texto
    assert "| Coste en tokens | no declarado en la descripcion |" in texto
    assert "| Coste por criterio verificado | sin coste declarado |" in texto


def test_un_pr_sin_spec_no_imputa_coste_a_ningun_criterio(tmp_path):
    escribir_resultados(tmp_path)
    paquete = evidencia_pr.montar(CUERPO_CON_COSTE, "origin/main", tmp_path)
    assert paquete["conformidad"]["veredicto"] == "sin spec"
    assert paquete["coste_por_criterio_usd"] is None
    assert "no imputable: ningun criterio verificado (gobierno)" in evidencia_pr.markdown(paquete)


@pytest.mark.parametrize("veredicto, verificados", [("conforme", ["CA-06"]), ("no_conforme", [])])
def test_solo_cuentan_los_criterios_de_un_pr_conforme(monkeypatch, veredicto, verificados):
    class VeredictoFalso:
        def a_dict(self):
            return {"veredicto": veredicto, "criterios_cubiertos": ["CA-06"]}
    monkeypatch.setattr(evidencia_pr, "archivos", lambda base: [])
    monkeypatch.setattr(evidencia_pr, "evaluar", lambda entrada, spec: VeredictoFalso())
    cuerpo = "AULA_SPEC_ID: SPEC-002\nAULA_CRITERIOS: CA-06\n"
    assert evidencia_pr.resumen_conformidad(cuerpo, "origin/main")["verificados"] == verificados


def test_cuenta_los_hallazgos_de_seguridad_sin_repetir_vulnerabilidades(tmp_path):
    escribir_resultados(tmp_path, bandit=["HIGH", "MEDIUM", "LOW", "LOW"],
                        vulnerabilidades={"starlette": ["PYSEC-1", "PYSEC-1", "PYSEC-2"]})
    seguridad = evidencia_pr.resumen_seguridad(tmp_path / "bandit.json",
                                               tmp_path / "pip-audit.json")
    assert seguridad["bandit"] == {"HIGH": 1, "MEDIUM": 1, "LOW": 2}
    assert seguridad["vulnerabilidades"] == {"starlette": ["PYSEC-1", "PYSEC-2"]}


def test_lee_el_coste_aunque_la_descripcion_llegue_con_finales_crlf(tmp_path, monkeypatch):
    simular_conformidad(monkeypatch, [])
    paquete = evidencia_pr.montar(CUERPO_CON_COSTE.replace("\n", "\r\n"), "origin/main", tmp_path)
    assert paquete["coste"] == {"tokens": 1000, "usd": 3.0}
