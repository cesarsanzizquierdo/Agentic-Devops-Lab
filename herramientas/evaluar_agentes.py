"""Evalua cada agente y guarda su informe versionado en evals/informes/<agente>/.

Cada informe dice que version exacta del agente se evaluo (el sha256 de sus ficheros), cuando
y con que resultado. El manifiesto del agente apunta a su informe, y el gate de manifiesto
comprueba que la fecha y los hashes coinciden.

Hay dos tipos de evaluacion:
  dorado   conformidad: sus casos etiquetados de evals/dorado_ejemplo, medidos con
           agentes/conformidad/evaluar.py. Supera con precision >= 0,80 y recall >= 0,85 (S4a).
           El conjunto dorado no se versiona (.gitignore): esta evaluacion solo se hace en local.
  tests    el resto: los tests de casos de cada agente. Supera si pasan todos.

Uso:
    python herramientas/evaluar_agentes.py                   # evalua los seis y muestra el resultado
    python herramientas/evaluar_agentes.py --guardar         # ademas guarda los informes
    python herramientas/evaluar_agentes.py --agente triaje   # solo uno
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CARPETA_INFORMES = RAIZ / "evals" / "informes"
CONJUNTO_DORADO = RAIZ / "evals" / "dorado_ejemplo"

PRECISION_MINIMA = 0.80
RECALL_MINIMO = 0.85

# Triaje y modernizacion llegan al servidor MCP a traves del contrato de la flotilla.
DEPENDENCIAS_MCP_FLOTILLA = [
    "agentes/flotilla/mcp.py",
    "agentes/flotilla/contrato.py",
    "agentes/flotilla/contrato.json",
    "agentes/mcp_aula/servidor.py",
]

# Por cada agente: su nombre, los ficheros que se hashean (el primero es el principal), como se
# evalua y que cubre la evaluacion. Los ficheros son los mismos que declara su manifiesto.
AGENTES = {
    "conformidad": {
        "agente": "conformidad-spec",
        "ficheros": [
            "agentes/conformidad/agente.py",
            "herramientas/conformidad_pr.py",
            "agentes/conformidad/evaluar.py",
            "agentes/mcp_aula/servidor.py",
        ],
        "tipo": "dorado",
        "alcance": "comportamiento: casos etiquetados del conjunto dorado",
    },
    "triaje": {
        "agente": "triaje-pipeline",
        "ficheros": ["agentes/triaje/agente.py"] + DEPENDENCIAS_MCP_FLOTILLA,
        "tipo": "tests",
        "tests": ["tests/test_agente_triaje.py"],
        "alcance": "comportamiento: tests con fallos de pytest concretos y su clasificacion",
    },
    "modernizacion": {
        "agente": "modernizacion-legado",
        "ficheros": ["agentes/modernizacion/agente.py"] + DEPENDENCIAS_MCP_FLOTILLA,
        "tipo": "tests",
        "tests": ["tests/test_agente_modernizacion.py"],
        "alcance": "comportamiento: tests con codigo de ejemplo y los hallazgos esperados",
    },
    "coordinador": {
        "agente": "coordinador-flotilla",
        "ficheros": [
            "agentes/flotilla/coordinador.py",
            "agentes/flotilla/decisiones.py",
            "agentes/flotilla/grabacion.py",
            "agentes/flotilla/worktrees.py",
            "agentes/flotilla/contrato.py",
            "agentes/flotilla/contrato.json",
        ],
        "tipo": "tests",
        "tests": [
            "tests/test_coordinador_flotilla.py",
            "tests/test_flotilla_decisiones.py",
            "tests/test_contrato_flotilla.py",
            "tests/test_flotilla_mcp.py",
        ],
        "alcance": "comportamiento: ciclo en paralelo, conflictos, handoffs y contrato",
    },
    "implementador": {
        "agente": "implementador",
        "ficheros": [".claude/agents/implementador.md"],
        "tipo": "tests",
        "tests": ["tests/test_subagentes.py"],
        "alcance": "configuracion: herramientas y modelo. Su comportamiento no se evalua con "
                   "casos: depende de un modelo y cada ejecucion consume tokens",
    },
    "revisor": {
        "agente": "revisor",
        "ficheros": [".claude/agents/revisor.md"],
        "tipo": "tests",
        "tests": ["tests/test_subagentes.py"],
        "alcance": "configuracion: herramientas y modelo. Su comportamiento no se evalua con "
                   "casos: depende de un modelo y cada ejecucion consume tokens",
    },
}

# conformidad ya tiene evaluacion_v0.json y evaluacion_v1.json de S4a en el primer nivel de
# evals/informes/. No se mueven, porque el verificador de S4a los cuenta ahi, y su numeracion
# sigue en v2.
PRIMERA_VERSION = {"conformidad": 2}

PATRON_INFORME = re.compile(r"^evaluacion_v(\d+)\.json$")


def hash_de(ruta_relativa: str) -> str:
    """sha256 del fichero tal como esta en el disco."""
    contenido = (RAIZ / ruta_relativa).read_bytes()
    return hashlib.sha256(contenido).hexdigest()


def hashes_de(ficheros: list) -> dict:
    hashes = {}
    for ruta in ficheros:
        hashes[ruta] = hash_de(ruta)
    return hashes


def siguiente_version(nombre: str) -> int:
    """La version del proximo informe del agente: la ultima de su carpeta mas uno."""
    carpeta = CARPETA_INFORMES / nombre
    versiones = []
    if carpeta.exists():
        for fichero in carpeta.iterdir():
            coincidencia = PATRON_INFORME.match(fichero.name)
            if coincidencia:
                versiones.append(int(coincidencia.group(1)))
    if not versiones:
        return PRIMERA_VERSION.get(nombre, 1)
    return max(versiones) + 1


def evaluar_con_dorado() -> dict:
    """Ejecuta el conjunto dorado de conformidad con su propio evaluador."""
    if str(RAIZ) not in sys.path:
        sys.path.insert(0, str(RAIZ))
    from agentes.conformidad.evaluar import ejecutar

    medida = ejecutar(CONJUNTO_DORADO)
    supera = medida["precision"] >= PRECISION_MINIMA and medida["recall"] >= RECALL_MINIMO
    resultado = {
        "casos": medida["casos"],
        "precision": medida["precision"],
        "recall": medida["recall"],
        "f1": medida["f1"],
        "matriz": medida["matriz"],
        "detalle": medida["detalle"],
    }
    comando = "python -m agentes.conformidad.evaluar"
    return {"resultado": resultado, "supera": supera, "comando": comando}


def contar_en_resumen(resumen: str, palabra: str) -> int:
    """Lee un numero de la ultima linea de pytest, por ejemplo "11 passed" o "1 failed"."""
    coincidencia = re.search(r"(\d+) %s" % palabra, resumen)
    if coincidencia:
        return int(coincidencia.group(1))
    return 0


def evaluar_con_tests(tests: list) -> dict:
    """Ejecuta los tests del agente en un proceso aparte, como en el CI."""
    orden = [sys.executable, "-m", "pytest"] + tests + ["-q", "-p", "no:cacheprovider"]
    entorno = dict(os.environ, PYTHONPATH="src")
    proceso = subprocess.run(orden, cwd=RAIZ, env=entorno, capture_output=True, text=True)

    lineas = proceso.stdout.strip().splitlines()
    resumen = lineas[-1] if lineas else ""
    pasados = contar_en_resumen(resumen, "passed")
    fallados = contar_en_resumen(resumen, "failed") + contar_en_resumen(resumen, "error")

    resultado = {"tests_pasados": pasados, "tests_fallados": fallados, "resumen": resumen}
    supera = proceso.returncode == 0 and pasados > 0 and fallados == 0
    comando = "python -m pytest " + " ".join(tests) + " -q"
    return {"resultado": resultado, "supera": supera, "comando": comando}


def evaluar(nombre: str) -> dict:
    """Evalua un agente y devuelve su informe, todavia sin version."""
    datos = AGENTES[nombre]
    if datos["tipo"] == "dorado":
        evaluacion = evaluar_con_dorado()
    else:
        evaluacion = evaluar_con_tests(datos["tests"])

    return {
        "agente": datos["agente"],
        "fecha": date.today().isoformat(),
        "tipo": datos["tipo"],
        "alcance": datos["alcance"],
        "supera": evaluacion["supera"],
        "resultado": evaluacion["resultado"],
        "hashes": hashes_de(datos["ficheros"]),
        "comando": evaluacion["comando"],
    }


def guardar(nombre: str, informe: dict) -> Path:
    """Guarda el informe en evals/informes/<nombre>/evaluacion_vN.json con la version siguiente."""
    version = siguiente_version(nombre)
    informe_con_version = dict(informe, version_evaluacion="v%d" % version)

    carpeta = CARPETA_INFORMES / nombre
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / ("evaluacion_v%d.json" % version)
    texto = json.dumps(informe_con_version, ensure_ascii=False, indent=2) + "\n"
    ruta.write_text(texto, encoding="utf-8", newline="\n")
    return ruta


def principal(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evalua los agentes y guarda sus informes.")
    parser.add_argument("--agente", choices=sorted(AGENTES), help="evalua solo este agente")
    parser.add_argument("--guardar", action="store_true",
                        help="guarda cada informe en evals/informes/<agente>/")
    args = parser.parse_args(argv)

    if args.agente:
        nombres = [args.agente]
    else:
        nombres = list(AGENTES)

    todos_superan = True
    for nombre in nombres:
        informe = evaluar(nombre)
        estado = "supera" if informe["supera"] else "NO SUPERA"
        print("%-14s %-9s %s" % (nombre, estado, informe["comando"]))
        if not informe["supera"]:
            todos_superan = False
        if args.guardar:
            ruta = guardar(nombre, informe)
            print("               informe: %s" % ruta.relative_to(RAIZ).as_posix())

    if todos_superan:
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(principal())
