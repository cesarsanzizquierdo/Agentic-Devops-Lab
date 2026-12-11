"""Monta el paquete de evidencia de un PR: tests, cobertura, conformidad, seguridad y coste.

Lee los resultados que deja .github/workflows/evidencia_pr.yml (pytest, bandit y pip-audit),
evalua la conformidad del PR con el mismo agente que conformidad_pr.yml y lee el coste del bloque
"## Coste" de la descripcion. Escribe evidencia.md y evidencia.json. Informa, no bloquea: si falta
un resultado, su fila dice "no disponible" y baja la completitud.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
# Lanzado como "python herramientas/evidencia_pr.py", Python solo ve herramientas/.
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from agentes.conformidad.agente import CONFORME, evaluar  # noqa: E402
from herramientas.conformidad_pr import archivos, metadatos  # noqa: E402
from herramientas.evaluar_agentes import contar_en_resumen  # noqa: E402

NO_DISPONIBLE = "no disponible"


def leer_json(ruta: Path):
    """El contenido de un fichero JSON, o None si no existe o no se puede leer."""
    if not ruta.is_file():
        return None
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def resumen_tests(ruta: Path):
    """Pasados y fallados, de la ultima linea de pytest ("264 passed in 21.40s")."""
    if not ruta.is_file():
        return None
    lineas = ruta.read_text(encoding="utf-8").strip().splitlines()
    if not lineas:
        return None
    ultima = lineas[-1]
    fallados = contar_en_resumen(ultima, "failed") + contar_en_resumen(ultima, "error")
    return {"pasados": contar_en_resumen(ultima, "passed"), "fallados": fallados}


def resumen_cobertura(ruta: Path):
    datos = leer_json(ruta)
    if datos is None:
        return None
    return round(datos["totals"]["percent_covered"], 1)


def resumen_conformidad(cuerpo: str, base: str) -> dict:
    """El veredicto del agente de conformidad sobre el PR, como en conformidad_pr.yml.

    Un criterio cuenta como verificado si tiene test y el veredicto del PR es "conforme".
    """
    try:
        spec, criterios = metadatos(cuerpo)
    except ValueError:
        return {"veredicto": "sin spec", "spec": None, "verificados": []}
    entrada = {"id": "pr", "ficheros": archivos(base), "criterios_declarados": criterios}
    veredicto = evaluar(entrada, spec).a_dict()
    verificados = []
    if veredicto["veredicto"] == CONFORME:
        verificados = veredicto["criterios_cubiertos"]
    return {"veredicto": veredicto["veredicto"], "spec": spec, "verificados": verificados}


def resumen_seguridad(ruta_bandit: Path, ruta_pip_audit: Path):
    """Hallazgos de bandit por severidad y vulnerabilidades de pip-audit por paquete."""
    bandit = leer_json(ruta_bandit)
    pip_audit = leer_json(ruta_pip_audit)
    if bandit is None or pip_audit is None:
        return None
    hallazgos = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for resultado in bandit["results"]:
        severidad = resultado["issue_severity"]
        hallazgos[severidad] = hallazgos.get(severidad, 0) + 1
    # pip-audit puede repetir una vulnerabilidad: se cuentan los identificadores distintos.
    vulnerables = {}
    for dependencia in pip_audit["dependencies"]:
        identificadores = set()
        for vulnerabilidad in dependencia.get("vulns", []):
            identificadores.add(vulnerabilidad["id"])
        if identificadores:
            vulnerables[dependencia["name"]] = sorted(identificadores)
    return {"bandit": hallazgos, "vulnerabilidades": vulnerables}


def coste_declarado(cuerpo: str):
    """Tokens y USD del bloque "## Coste" que genera herramientas/coste_tokens_agentes.py."""
    tokens = re.search(r"^- Tokens: (\d+)$", cuerpo, re.M)
    usd = re.search(r"^- Coste equivalente API \(USD\): ([\d.]+)$", cuerpo, re.M)
    if not tokens or not usd:
        return None
    return {"tokens": int(tokens.group(1)), "usd": float(usd.group(1))}


def coste_por_criterio(coste, conformidad: dict):
    """USD por criterio verificado. Sin criterios verificados, el coste es de gobierno."""
    if coste is None or not conformidad["verificados"]:
        return None
    return round(coste["usd"] / len(conformidad["verificados"]), 2)


def montar(cuerpo: str, base: str, carpeta: Path) -> dict:
    cuerpo = cuerpo.replace("\r\n", "\n")
    conformidad = resumen_conformidad(cuerpo, base)
    coste = coste_declarado(cuerpo)
    paquete = {
        "tests": resumen_tests(carpeta / "pytest.txt"),
        "cobertura": resumen_cobertura(carpeta / "cobertura.json"),
        "conformidad": conformidad,
        "seguridad": resumen_seguridad(carpeta / "bandit.json", carpeta / "pip-audit.json"),
        "coste": coste,
        "coste_por_criterio_usd": coste_por_criterio(coste, conformidad),
    }
    completas = 1  # la conformidad siempre tiene resultado, aunque sea "sin spec"
    for clave in ("tests", "cobertura", "seguridad", "coste"):
        if paquete[clave] is not None:
            completas += 1
    paquete["completitud"] = "%d/5" % completas
    return paquete


def filas(paquete: dict) -> list:
    """Las filas (evidencia, resultado) de la tabla del paquete."""
    tests = paquete["tests"]
    texto_tests = NO_DISPONIBLE
    if tests is not None:
        texto_tests = "%d pasados, %d fallados" % (tests["pasados"], tests["fallados"])

    texto_cobertura = NO_DISPONIBLE
    if paquete["cobertura"] is not None:
        texto_cobertura = "%.1f %% de src/aula" % paquete["cobertura"]

    conformidad = paquete["conformidad"]
    texto_conformidad = conformidad["veredicto"]
    if conformidad["spec"]:
        verificados = ", ".join(conformidad["verificados"]) or "ninguno"
        texto_conformidad = "%s (%s). Criterios verificados: %s" % (
            conformidad["veredicto"], conformidad["spec"], verificados)

    texto_bandit = NO_DISPONIBLE
    texto_dependencias = NO_DISPONIBLE
    seguridad = paquete["seguridad"]
    if seguridad is not None:
        bandit = seguridad["bandit"]
        texto_bandit = "%d altos, %d medios, %d bajos" % (bandit["HIGH"], bandit["MEDIUM"],
                                                          bandit["LOW"])
        total = 0
        for identificadores in seguridad["vulnerabilidades"].values():
            total += len(identificadores)
        texto_dependencias = "ninguna vulnerabilidad conocida"
        if total:
            paquetes = ", ".join(sorted(seguridad["vulnerabilidades"]))
            texto_dependencias = "%d vulnerabilidades conocidas en: %s" % (total, paquetes)

    texto_coste = "no declarado en la descripcion"
    if paquete["coste"] is not None:
        texto_coste = "%d tokens, %.2f USD equivalente API" % (paquete["coste"]["tokens"],
                                                               paquete["coste"]["usd"])

    texto_por_criterio = "no imputable: ningun criterio verificado (gobierno)"
    if paquete["coste"] is None:
        texto_por_criterio = "sin coste declarado"
    elif paquete["coste_por_criterio_usd"] is not None:
        texto_por_criterio = "%.2f USD" % paquete["coste_por_criterio_usd"]

    return [
        ("Tests", texto_tests),
        ("Cobertura", texto_cobertura),
        ("Conformidad", texto_conformidad),
        ("Seguridad del codigo (bandit)", texto_bandit),
        ("Seguridad de las dependencias (pip-audit)", texto_dependencias),
        ("Coste en tokens", texto_coste),
        ("Coste por criterio verificado", texto_por_criterio),
    ]


def markdown(paquete: dict) -> str:
    lineas = ["## Paquete de evidencia del PR", "", "| Evidencia | Resultado |", "|---|---|"]
    for evidencia, resultado in filas(paquete):
        lineas.append("| %s | %s |" % (evidencia, resultado))
    lineas.append("")
    lineas.append("Completitud: %s" % paquete["completitud"])
    return "\n".join(lineas) + "\n"


def principal(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(description="Paquete de evidencia de un PR.")
    parser.add_argument("--cuerpo", required=True, help="fichero con la descripcion del PR")
    parser.add_argument("--base", default="origin/main", help="rama contra la que va el PR")
    parser.add_argument("--resultados", type=Path, default=Path("."),
                        help="carpeta con pytest.txt, cobertura.json, bandit.json y pip-audit.json")
    args = parser.parse_args(argv)

    cuerpo = Path(args.cuerpo).read_text(encoding="utf-8")
    paquete = montar(cuerpo, args.base, args.resultados)
    texto = markdown(paquete)
    (args.resultados / "evidencia.md").write_text(texto, encoding="utf-8")
    (args.resultados / "evidencia.json").write_text(
        json.dumps(paquete, ensure_ascii=False, indent=2), encoding="utf-8")
    print(texto)
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
