"""Comprobaciones del gate de manifiesto que el validador de la plantilla no hace.

herramientas/validar_manifiesto.py viene de la plantilla y no se modifica. Comprueba los campos
obligatorios, el nivel de autonomia, el hash del fichero principal (`codigo`) y que la evaluacion
no tenga mas de 30 dias. Este script lo complementa con tres comprobaciones:

  A  Cada fichero de agente esta en algun manifiesto. El validador de la plantilla solo valida
     los manifiestos que existen: un agentes/recomendador/agente.py sin manifiesto no lo ve.
  B  El hash de cada fichero de `codigo_adicional` coincide. El de la plantilla solo mira el
     fichero principal: un cambio en agentes/flotilla/decisiones.py no cambia el hash de
     coordinador.py.
  C  La evaluacion referenciada respalda al manifiesto: el informe existe, supera su evaluacion,
     su fecha es la del manifiesto y sus hashes son los que declara el manifiesto. Asi no basta
     con cambiar la fecha del manifiesto sin volver a evaluar. Ademas, la evaluacion vale 30 dias
     como maximo y su fecha no puede estar en el futuro: la plantilla lee `caducidad_dias` del
     propio manifiesto, y con 365 (o con una fecha futura) la evaluacion no caducaria.

El gate (.github/workflows/gate-manifiesto.yml) ejecuta los dos scripts y bloquea el merge si
falla cualquiera. Sale con 0 si todo esta en orden y con 1 si hay algun error.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import date
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[1]
CARPETA_MANIFIESTOS = RAIZ / "manifiestos"

# La tarea 2 de S6: la evaluacion no puede tener mas de 30 dias.
CADUCIDAD_MAXIMA_DIAS = 30

# Los ficheros de agentes/ que forman parte de un agente. Los __init__.py estan vacios.
EXTENSIONES_DE_AGENTE = (".py", ".json")


def hash_de(fichero: Path) -> str:
    return hashlib.sha256(fichero.read_bytes()).hexdigest()


def cargar_manifiestos() -> dict:
    """Devuelve {nombre del fichero: contenido} de cada manifiesto."""
    manifiestos = {}
    rutas = sorted(CARPETA_MANIFIESTOS.glob("*.yaml")) + sorted(CARPETA_MANIFIESTOS.glob("*.yml"))
    for ruta in rutas:
        manifiestos[ruta.name] = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    return manifiestos


def ficheros_de_agentes() -> list:
    """Los .py y .json de agentes/ (sin __init__.py) y los subagentes de .claude/agents/."""
    ficheros = []
    for ruta in sorted((RAIZ / "agentes").rglob("*")):
        if not ruta.is_file() or "__pycache__" in ruta.parts:
            continue
        if ruta.suffix in EXTENSIONES_DE_AGENTE and ruta.name != "__init__.py":
            ficheros.append(ruta.relative_to(RAIZ).as_posix())

    for ruta in sorted((RAIZ / ".claude" / "agents").glob("*.md")):
        ficheros.append(ruta.relative_to(RAIZ).as_posix())
    return ficheros


def ficheros_declarados(manifiesto: dict) -> dict:
    """Devuelve {ruta: hash declarado} del fichero principal y de los adicionales."""
    declarados = {}
    codigo = manifiesto.get("codigo") or {}
    if codigo.get("ruta"):
        declarados[codigo["ruta"]] = codigo.get("hash_sha256")

    for entrada in manifiesto.get("codigo_adicional") or []:
        declarados[entrada["ruta"]] = entrada["hash_sha256"]
    return declarados


def comprobar_a(manifiestos: dict) -> list:
    """A: ningun fichero de agente se queda sin manifiesto."""
    cubiertos = set()
    for manifiesto in manifiestos.values():
        cubiertos.update(ficheros_declarados(manifiesto))

    errores = []
    for ruta in ficheros_de_agentes():
        if ruta not in cubiertos:
            errores.append("A: %s no esta en ningun manifiesto" % ruta)
    return errores


def comprobar_b(nombre: str, manifiesto: dict) -> list:
    """B: el hash de cada fichero adicional es el que declara el manifiesto."""
    errores = []
    for entrada in manifiesto.get("codigo_adicional") or []:
        fichero = RAIZ / entrada["ruta"]
        if not fichero.is_file():
            errores.append("B: %s: no existe %s" % (nombre, entrada["ruta"]))
        elif hash_de(fichero) != entrada["hash_sha256"]:
            errores.append("B: %s: hash_sha256 no coincide con %s" % (nombre, entrada["ruta"]))
    return errores


def comprobar_c(nombre: str, manifiesto: dict) -> list:
    """C: el informe de evaluacion existe, supera y corresponde a este manifiesto."""
    evaluacion = manifiesto.get("evaluacion") or {}
    ruta_informe = evaluacion.get("informe")
    if not ruta_informe:
        return ["C: %s: falta evaluacion.informe" % nombre]
    if not (RAIZ / ruta_informe).is_file():
        return ["C: %s: no existe el informe %s" % (nombre, ruta_informe)]

    informe = json.loads((RAIZ / ruta_informe).read_text(encoding="utf-8"))
    errores = []
    if not informe.get("supera"):
        errores.append("C: %s: el agente no supera la evaluacion de %s" % (nombre, ruta_informe))

    fecha_manifiesto = str(evaluacion.get("fecha"))
    if informe.get("fecha") != fecha_manifiesto:
        errores.append("C: %s: la fecha %s no es la del informe (%s)"
                       % (nombre, fecha_manifiesto, informe.get("fecha")))

    if informe.get("hashes") != ficheros_declarados(manifiesto):
        errores.append("C: %s: los hashes del manifiesto no son los evaluados en %s"
                       % (nombre, ruta_informe))
    return errores


def comprobar_vigencia(nombre: str, manifiesto: dict) -> list:
    """C: la evaluacion vale 30 dias como maximo y su fecha no esta en el futuro."""
    evaluacion = manifiesto.get("evaluacion") or {}
    errores = []
    caducidad = evaluacion.get("caducidad_dias", CADUCIDAD_MAXIMA_DIAS)
    if not isinstance(caducidad, int) or caducidad > CADUCIDAD_MAXIMA_DIAS:
        errores.append("C: %s: caducidad_dias es %s y el maximo es %d"
                       % (nombre, caducidad, CADUCIDAD_MAXIMA_DIAS))

    fecha = evaluacion.get("fecha")
    if isinstance(fecha, date) and fecha > date.today():
        errores.append("C: %s: la fecha de la evaluacion (%s) esta en el futuro" % (nombre, fecha))
    return errores


def principal() -> int:
    manifiestos = cargar_manifiestos()
    if not manifiestos:
        print("ERROR: no hay manifiestos que comprobar en manifiestos/")
        return 1

    errores = comprobar_a(manifiestos)
    for nombre, manifiesto in manifiestos.items():
        errores.extend(comprobar_b(nombre, manifiesto))
        errores.extend(comprobar_c(nombre, manifiesto))
        errores.extend(comprobar_vigencia(nombre, manifiesto))

    for error in errores:
        print("ERROR: %s" % error)
    if errores:
        return 1

    print("OK: %d manifiesto(s): cada agente tiene el suyo, hashes adicionales y evaluaciones en orden"
          % len(manifiestos))
    return 0


if __name__ == "__main__":
    sys.exit(principal())
