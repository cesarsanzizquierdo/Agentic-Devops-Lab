"""Mide el coste en tokens de un PR con el registro local de Claude Code.

Que se mide, que se estima y que se simula:
  medido    los tokens de cada mensaje del modelo, tal como los guarda Claude Code en
            ~/.claude/projects/<proyecto>/ (la sesion principal y sus subagentes).
  estimado  que tokens son de cada PR: los de los mensajes entre el commit del que sale la rama
            y su ultimo commit.
  simulado  el coste en USD a precio publico de la API: lo que pagaria una empresa que paga por
            uso. Con la suscripcion Pro (20 USD al mes) no hay factura por token, asi que el coste
            real es la cuota del mes repartida segun la parte del PR en el gasto de ese mes. Es una
            cota superior: la cuota cubre tambien el chat web, que no esta en el registro.

Uso:
    python herramientas/coste_tokens_agentes.py --rama S6-coste-tokens --base origin/main
    python herramientas/coste_tokens_agentes.py --merge 81aae58
    python herramientas/coste_tokens_agentes.py --desde 2026-11-03T10:06 --hasta 2026-11-09T15:56
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

# USD por millon de tokens. Opus 5.5 y Sonnet 5.5, tal como los publica la referencia oficial: sus
# lecturas de cache cuestan x0,05 de la entrada, no el x0,1 habitual. Haiku 4.5 solo publica
# entrada y salida: su cache sigue los multiplicadores estandar (escritura x1,25 a 5 min y x2 a
# 1 h, lectura x0,1).
FUENTE_PRECIOS = "precios publicos de la API de Anthropic, consultados el 2026-12-10"
PRECIOS_USD_POR_MILLON = {
    "claude-opus-5-5": {
        "entrada": 4.00, "salida": 20.00, "cache_5m": 5.00, "cache_1h": 8.00, "lectura_cache": 0.20,
    },
    "claude-sonnet-5-5": {
        "entrada": 2.00, "salida": 10.00, "cache_5m": 2.50, "cache_1h": 4.00, "lectura_cache": 0.10,
    },
    "claude-haiku-4-5-20251001": {
        "entrada": 1.00, "salida": 5.00, "cache_5m": 1.25, "cache_1h": 2.00, "lectura_cache": 0.10,
    },
}
TIPOS_DE_TOKEN = ("entrada", "salida", "cache_5m", "cache_1h", "lectura_cache")
CUOTA_PRO_USD_MES = 20.0


def carpeta_de_registros() -> Path:
    """Claude Code guarda cada proyecto en ~/.claude/projects/, con un nombre que es la ruta
    del repositorio con todo lo que no es letra o numero cambiado por "-"."""
    nombre = re.sub(r"[^A-Za-z0-9]", "-", str(RAIZ))
    return Path.home() / ".claude" / "projects" / nombre


def tokens_del_mensaje(uso: dict) -> dict:
    """Reparte el `usage` de un mensaje en los cinco tipos de token que tienen precio distinto."""
    escritura = uso.get("cache_creation") or {}
    cache_1h = escritura.get("ephemeral_1h_input_tokens", 0)
    return {
        "entrada": uso.get("input_tokens", 0),
        "salida": uso.get("output_tokens", 0),
        "cache_5m": uso.get("cache_creation_input_tokens", 0) - cache_1h,
        "cache_1h": cache_1h,
        "lectura_cache": uso.get("cache_read_input_tokens", 0),
    }


def leer_mensajes(carpeta: Path) -> list:
    """Un registro por mensaje del modelo: momento, modelo y tokens.

    Claude Code escribe cada mensaje en varias lineas (una por bloque) con el mismo id y el mismo
    `usage`: se guarda por id para contarlo una sola vez.
    """
    por_id = {}
    for fichero in sorted(carpeta.rglob("*.jsonl")):
        with fichero.open(encoding="utf-8") as lineas:
            for linea in lineas:
                if '"usage"' not in linea:
                    continue
                try:
                    entrada = json.loads(linea)
                except json.JSONDecodeError:
                    continue
                mensaje = entrada.get("message") or {}
                if entrada.get("type") != "assistant" or not mensaje.get("usage"):
                    continue
                if mensaje.get("model") == "<synthetic>":
                    continue
                por_id[mensaje["id"]] = {
                    "momento": datetime.fromisoformat(entrada["timestamp"].replace("Z", "+00:00")),
                    "modelo": mensaje["model"],
                    "tokens": tokens_del_mensaje(mensaje["usage"]),
                }
    return list(por_id.values())


def fecha_del_commit(referencia: str) -> datetime:
    orden = ["git", "log", "-1", "--format=%cI", referencia]
    texto = subprocess.run(orden, cwd=RAIZ, capture_output=True, text=True, check=True).stdout
    return datetime.fromisoformat(texto.strip())


def ventana_de_rama(rama: str, base: str) -> tuple:
    """Desde el commit del que sale la rama hasta su ultimo commit."""
    orden = ["git", "rev-list", "--reverse", "%s..%s" % (base, rama)]
    commits = subprocess.run(orden, cwd=RAIZ, capture_output=True, text=True, check=True).stdout.split()
    if not commits:
        raise SystemExit("la rama %s no tiene commits propios respecto a %s" % (rama, base))
    return fecha_del_commit(commits[0] + "^"), fecha_del_commit(rama)


def ventana_de_merge(merge: str) -> tuple:
    """La ventana de un PR ya mergeado: su rama es el segundo padre del merge commit."""
    return ventana_de_rama(merge + "^2", merge + "^1")


def sumar(mensajes: list, desde: datetime, hasta: datetime) -> dict:
    """{modelo: {tipo: tokens}} de los mensajes dentro de la ventana."""
    totales = {}
    for mensaje in mensajes:
        if not desde <= mensaje["momento"] <= hasta:
            continue
        if mensaje["modelo"] not in totales:
            totales[mensaje["modelo"]] = dict.fromkeys(TIPOS_DE_TOKEN, 0)
        for tipo in TIPOS_DE_TOKEN:
            totales[mensaje["modelo"]][tipo] += mensaje["tokens"][tipo]
    return totales


def coste_api(totales: dict) -> float:
    coste = 0.0
    for modelo, tokens in totales.items():
        precios = PRECIOS_USD_POR_MILLON.get(modelo)
        if precios is None:
            print("aviso: %s no tiene precio en la tabla y no suma coste" % modelo, file=sys.stderr)
            continue
        for tipo in TIPOS_DE_TOKEN:
            coste += tokens[tipo] * precios[tipo] / 1_000_000
    return coste


def primer_dia_del_mes(momento: datetime) -> datetime:
    return momento.astimezone(timezone.utc).replace(day=1, hour=0, minute=0, second=0,
                                                    microsecond=0)


def primer_dia_del_mes_siguiente(inicio: datetime) -> datetime:
    if inicio.month == 12:
        return inicio.replace(year=inicio.year + 1, month=1)
    return inicio.replace(month=inicio.month + 1)


def coste_real_pro(mensajes: list, desde: datetime, hasta: datetime) -> float:
    """La cuota Pro repartida mes a mes: en cada mes que toca el PR, la parte de su coste API.

    Mes a mes porque un PR que cruza de un mes a otro paga una parte de cada cuota, y nunca mas
    de la cuota entera de un mes.
    """
    total = 0.0
    inicio = primer_dia_del_mes(desde)
    while inicio <= hasta:
        siguiente = primer_dia_del_mes_siguiente(inicio)
        fin = siguiente - timedelta(microseconds=1)
        coste_del_mes = coste_api(sumar(mensajes, inicio, fin))
        coste_del_pr = coste_api(sumar(mensajes, max(desde, inicio), min(hasta, fin)))
        if coste_del_mes > 0:
            total += CUOTA_PRO_USD_MES * coste_del_pr / coste_del_mes
        inicio = siguiente
    return total


def medir(mensajes: list, desde: datetime, hasta: datetime) -> dict:
    totales = sumar(mensajes, desde, hasta)
    tokens = 0
    for por_tipo in totales.values():
        tokens += sum(por_tipo.values())
    coste = coste_api(totales)
    return {
        "desde": desde.isoformat(), "hasta": hasta.isoformat(), "tokens": tokens,
        "tokens_por_modelo": totales, "coste_api_usd": round(coste, 2),
        "coste_real_pro_usd": round(coste_real_pro(mensajes, desde, hasta), 2),
        "fuente_precios": FUENTE_PRECIOS,
    }


def bloque_markdown(medida: dict) -> str:
    """El bloque "## Coste" para la descripcion del PR. El paquete de evidencia lo lee."""
    desde = datetime.fromisoformat(medida["desde"]).astimezone(timezone.utc)
    hasta = datetime.fromisoformat(medida["hasta"]).astimezone(timezone.utc)
    return "\n".join([
        "## Coste",
        "",
        "- Tokens: %d" % medida["tokens"],
        "- Coste equivalente API (USD): %.2f" % medida["coste_api_usd"],
        "- Coste real con Claude Pro (USD): %.2f" % medida["coste_real_pro_usd"],
        "- Ventana: %s a %s (UTC)" % (desde.strftime("%Y-%m-%d %H:%M"), hasta.strftime("%Y-%m-%d %H:%M")),
        "",
        "Medido con `herramientas/coste_tokens_agentes.py` sobre el registro local de Claude Code "
        "(%s)." % FUENTE_PRECIOS,
    ])


def a_utc(texto: str) -> datetime:
    momento = datetime.fromisoformat(texto)
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento


def principal(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(description="Coste en tokens de un PR o de un periodo.")
    parser.add_argument("--rama", help="rama del PR, aun sin mergear")
    parser.add_argument("--base", default="origin/main", help="rama de la que sale (--rama)")
    parser.add_argument("--merge", help="merge commit de un PR ya mergeado")
    parser.add_argument("--desde", help="inicio del periodo, ISO 8601 (UTC si no lleva zona)")
    parser.add_argument("--hasta", help="fin del periodo, ISO 8601 (UTC si no lleva zona)")
    parser.add_argument("--registros", type=Path, help="carpeta del registro de Claude Code")
    parser.add_argument("--json", action="store_true", help="salida en JSON en lugar de Markdown")
    args = parser.parse_args(argv)

    if args.merge:
        desde, hasta = ventana_de_merge(args.merge)
    elif args.rama:
        desde, hasta = ventana_de_rama(args.rama, args.base)
    elif args.desde and args.hasta:
        desde, hasta = a_utc(args.desde), a_utc(args.hasta)
    else:
        parser.error("indica --rama, --merge o --desde y --hasta")

    mensajes = leer_mensajes(args.registros or carpeta_de_registros())
    medida = medir(mensajes, desde, hasta)
    if args.json:
        print(json.dumps(medida, ensure_ascii=False, indent=2))
    else:
        print(bloque_markdown(medida))
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
