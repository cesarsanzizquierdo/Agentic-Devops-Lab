"""Tests de herramientas/comprobar_manifiestos.py: las comprobaciones A, B y C del gate.

Cada test monta un repositorio de ejemplo en tmp_path: un agente con un fichero adicional, su
informe de evaluacion y su manifiesto. Los manifiestos reales no se comprueban aqui: si una
evaluacion caducara, la suite se pondria en rojo y bloquearia todos los commits. Eso es trabajo
del gate.
"""
import hashlib
import json
from datetime import date, timedelta

import yaml

from herramientas import comprobar_manifiestos

FECHA = date(2026, 12, 10)
INFORME = "evals/informes/ejemplo/evaluacion_v1.json"


def escribir(raiz, ruta, texto):
    fichero = raiz / ruta
    fichero.parent.mkdir(parents=True, exist_ok=True)
    fichero.write_text(texto, encoding="utf-8", newline="\n")


def sha256(raiz, ruta):
    return hashlib.sha256((raiz / ruta).read_bytes()).hexdigest()


def preparar_repositorio(raiz, monkeypatch):
    """Un agente en orden: dos ficheros, un informe que los evalua y un manifiesto que los declara."""
    monkeypatch.setattr(comprobar_manifiestos, "RAIZ", raiz)
    monkeypatch.setattr(comprobar_manifiestos, "CARPETA_MANIFIESTOS", raiz / "manifiestos")
    escribir(raiz, "agentes/ejemplo/__init__.py", "")
    escribir(raiz, "agentes/ejemplo/agente.py", "def decidir():\n    return 1\n")
    escribir(raiz, "agentes/ejemplo/reglas.py", "LIMITE = 3\n")

    hashes = {
        "agentes/ejemplo/agente.py": sha256(raiz, "agentes/ejemplo/agente.py"),
        "agentes/ejemplo/reglas.py": sha256(raiz, "agentes/ejemplo/reglas.py"),
    }
    informe = {"agente": "ejemplo", "fecha": FECHA.isoformat(), "supera": True, "hashes": hashes}
    escribir(raiz, INFORME, json.dumps(informe))

    manifiesto = {
        "agente": "ejemplo",
        "evaluacion": {"fecha": FECHA, "caducidad_dias": 30, "informe": INFORME},
        "codigo": {"ruta": "agentes/ejemplo/agente.py",
                   "hash_sha256": hashes["agentes/ejemplo/agente.py"]},
        "codigo_adicional": [{"ruta": "agentes/ejemplo/reglas.py",
                              "hash_sha256": hashes["agentes/ejemplo/reglas.py"]}],
    }
    escribir(raiz, "manifiestos/ejemplo.yaml", yaml.safe_dump(manifiesto))
    return manifiesto


def errores_del_gate(capsys):
    codigo = comprobar_manifiestos.principal()
    return codigo, capsys.readouterr().out


def test_con_todo_en_orden_el_gate_pasa(tmp_path, monkeypatch, capsys):
    preparar_repositorio(tmp_path, monkeypatch)
    codigo, salida = errores_del_gate(capsys)
    assert codigo == 0, salida


def test_sin_manifiestos_el_gate_falla(tmp_path, monkeypatch, capsys):
    preparar_repositorio(tmp_path, monkeypatch)
    (tmp_path / "manifiestos" / "ejemplo.yaml").unlink()
    codigo, salida = errores_del_gate(capsys)
    assert codigo == 1
    assert "no hay manifiestos" in salida


def test_a_un_agente_nuevo_sin_manifiesto_bloquea(tmp_path, monkeypatch, capsys):
    preparar_repositorio(tmp_path, monkeypatch)
    escribir(tmp_path, "agentes/recomendador/agente.py", "def recomendar():\n    return []\n")
    codigo, salida = errores_del_gate(capsys)
    assert codigo == 1
    assert "A: agentes/recomendador/agente.py no esta en ningun manifiesto" in salida


def test_a_un_subagente_sin_manifiesto_bloquea(tmp_path, monkeypatch, capsys):
    preparar_repositorio(tmp_path, monkeypatch)
    escribir(tmp_path, ".claude/agents/nuevo.md", "---\nname: nuevo\n---\n")
    codigo, salida = errores_del_gate(capsys)
    assert codigo == 1
    assert "A: .claude/agents/nuevo.md no esta en ningun manifiesto" in salida


def test_b_un_fichero_adicional_cambiado_bloquea(tmp_path, monkeypatch, capsys):
    preparar_repositorio(tmp_path, monkeypatch)
    escribir(tmp_path, "agentes/ejemplo/reglas.py", "LIMITE = 99\n")
    codigo, salida = errores_del_gate(capsys)
    assert codigo == 1
    assert "B: ejemplo.yaml: hash_sha256 no coincide con agentes/ejemplo/reglas.py" in salida


def test_c_cambiar_la_fecha_sin_volver_a_evaluar_bloquea(tmp_path, monkeypatch, capsys):
    manifiesto = preparar_repositorio(tmp_path, monkeypatch)
    manifiesto["evaluacion"]["fecha"] = date(2026, 12, 20)
    escribir(tmp_path, "manifiestos/ejemplo.yaml", yaml.safe_dump(manifiesto))
    codigo, salida = errores_del_gate(capsys)
    assert codigo == 1
    assert "C: ejemplo.yaml: la fecha 2026-12-20 no es la del informe (2026-12-10)" in salida


def test_c_un_informe_de_otra_version_del_codigo_bloquea(tmp_path, monkeypatch, capsys):
    """Cambia el codigo y su hash en el manifiesto, pero no se vuelve a evaluar."""
    manifiesto = preparar_repositorio(tmp_path, monkeypatch)
    escribir(tmp_path, "agentes/ejemplo/agente.py", "def decidir():\n    return 2\n")
    manifiesto["codigo"]["hash_sha256"] = sha256(tmp_path, "agentes/ejemplo/agente.py")
    escribir(tmp_path, "manifiestos/ejemplo.yaml", yaml.safe_dump(manifiesto))
    codigo, salida = errores_del_gate(capsys)
    assert codigo == 1
    assert "C: ejemplo.yaml: los hashes del manifiesto no son los evaluados" in salida


def test_c_un_informe_que_no_supera_bloquea(tmp_path, monkeypatch, capsys):
    preparar_repositorio(tmp_path, monkeypatch)
    informe = json.loads((tmp_path / INFORME).read_text(encoding="utf-8"))
    informe["supera"] = False
    escribir(tmp_path, INFORME, json.dumps(informe))
    codigo, salida = errores_del_gate(capsys)
    assert codigo == 1
    assert "C: ejemplo.yaml: el agente no supera la evaluacion" in salida


def test_c_una_caducidad_de_mas_de_30_dias_bloquea(tmp_path, monkeypatch, capsys):
    """La plantilla lee caducidad_dias del manifiesto: con 365, la evaluacion no caducaria."""
    manifiesto = preparar_repositorio(tmp_path, monkeypatch)
    manifiesto["evaluacion"]["caducidad_dias"] = 365
    escribir(tmp_path, "manifiestos/ejemplo.yaml", yaml.safe_dump(manifiesto))
    codigo, salida = errores_del_gate(capsys)
    assert codigo == 1
    assert "C: ejemplo.yaml: caducidad_dias es 365 y el maximo es 30" in salida


def test_c_una_fecha_futura_bloquea(tmp_path, monkeypatch, capsys):
    """Manifiesto e informe con la misma fecha futura: coherentes, pero nunca caducarian."""
    manifiesto = preparar_repositorio(tmp_path, monkeypatch)
    futura = date.today() + timedelta(days=10)
    informe = json.loads((tmp_path / INFORME).read_text(encoding="utf-8"))
    informe["fecha"] = futura.isoformat()
    escribir(tmp_path, INFORME, json.dumps(informe))
    manifiesto["evaluacion"]["fecha"] = futura
    escribir(tmp_path, "manifiestos/ejemplo.yaml", yaml.safe_dump(manifiesto))
    codigo, salida = errores_del_gate(capsys)
    assert codigo == 1
    assert "esta en el futuro" in salida
