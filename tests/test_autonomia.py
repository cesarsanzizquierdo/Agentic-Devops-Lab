"""Controles tecnicos que hacen cierto el nivel de autonomia de cada agente.

El nivel se declara en manifiestos/<agente>.yaml, pero declararlo no basta: cada test comprueba
el control que impide al agente hacer mas de lo que su nivel permite. La escala y la tabla de
todos los agentes estan en labs/S6-gobierno/autonomia.md.

Aqui solo estan los controles que no tenian test. Los demas ya los tenian: triaje en
tests/test_agente_triaje.py, y revisor e implementador en tests/test_subagentes.py y
tests/test_hooks.py.
"""
from pathlib import Path

import yaml

from agentes.flotilla import coordinador
from agentes.modernizacion import agente as modernizacion

RAIZ = Path(__file__).resolve().parents[1]
CARPETA_WORKFLOWS = RAIZ / ".github" / "workflows"

# Ordenes con las que un workflow podria mergear, aprobar o escribir en el repositorio.
ORDENES_QUE_DECIDEN = ("gh pr merge", "gh pr review", "git push")

LEGADO_DE_EJEMPLO = """\
DECIMALES = 2

def media(notas):
    return round(float(sum(notas)) / len(notas), DECIMALES)
"""


def ordenes_del_workflow(nombre: str) -> list:
    """Las ordenes `run` de todos los pasos de un workflow."""
    workflow = yaml.safe_load((CARPETA_WORKFLOWS / nombre).read_text(encoding="utf-8"))
    ordenes = []
    for trabajo in workflow["jobs"].values():
        for paso in trabajo["steps"]:
            ordenes.append(paso.get("run", ""))
    return ordenes


def foto_de_la_carpeta(carpeta: Path) -> dict:
    """{ruta relativa: contenido} de cada fichero de la carpeta."""
    foto = {}
    for fichero in sorted(carpeta.rglob("*")):
        if fichero.is_file():
            foto[fichero.relative_to(carpeta).as_posix()] = fichero.read_bytes()
    return foto


def test_conformidad_n3_su_workflow_solo_puede_leer_y_comentar():
    """N3: publica su veredicto en cada PR, pero el merge lo decide una persona."""
    texto = (CARPETA_WORKFLOWS / "conformidad_pr.yml").read_text(encoding="utf-8")
    permisos = yaml.safe_load(texto)["permissions"]

    assert permisos == {"contents": "read", "pull-requests": "write"}
    for orden in ordenes_del_workflow("conformidad_pr.yml"):
        for prohibida in ORDENES_QUE_DECIDEN:
            assert prohibida not in orden, prohibida


def test_coordinador_n2_ningun_workflow_lo_lanza():
    """N2: crea worktrees, lanza los agentes y graba el ciclo solo cuando lo lanza una persona."""
    for workflow in sorted(CARPETA_WORKFLOWS.glob("*.yml")):
        texto = workflow.read_text(encoding="utf-8")
        assert "agentes.flotilla.coordinador" not in texto, workflow.name
        assert "agentes/flotilla/coordinador.py" not in texto, workflow.name


def test_coordinador_n2_por_defecto_graba_en_la_carpeta_del_ciclo():
    """Por defecto; quien lo lanza puede elegir otra carpeta con --salida."""
    assert coordinador.SALIDA_DEL_CICLO == RAIZ / "labs" / "S4b-flotilla" / "ciclo"


def test_modernizacion_n1_propone_cambios_pero_no_toca_ningun_fichero(tmp_path, monkeypatch):
    """N1: sugiere. Propone tocar el legado, pero la carpeta queda igual byte a byte."""
    monkeypatch.setattr(modernizacion, "RAIZ", tmp_path)
    monkeypatch.setattr(modernizacion, "consultar", lambda agente, herramienta, argumentos: {})
    (tmp_path / "tests").mkdir()
    legado = tmp_path / "src" / "aula" / "legado" / "viejo.py"
    legado.parent.mkdir(parents=True)
    legado.write_text(LEGADO_DE_EJEMPLO, encoding="utf-8")
    antes = foto_de_la_carpeta(tmp_path)

    salida = modernizacion.proponer(["src/aula/legado/viejo.py"], "PLAN-2024")

    assert "src/aula/legado/viejo.py" in salida["propone_tocar"]
    assert foto_de_la_carpeta(tmp_path) == antes
