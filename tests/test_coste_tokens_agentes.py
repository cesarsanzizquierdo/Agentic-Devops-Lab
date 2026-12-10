"""Tests de herramientas/coste_tokens_agentes.py con un registro de ejemplo en tmp_path."""
import json
from datetime import datetime, timezone
from pathlib import Path

from herramientas import coste_tokens_agentes as coste

MILLON = 1_000_000


def momento(hora: str) -> datetime:
    return datetime.fromisoformat("2026-12-10T%s:00+00:00" % hora)


def linea(id_mensaje, hora, salida=0, lectura=0, escritura_1h=0,
          modelo="claude-opus-5-5", tipo="assistant"):
    """Una linea del registro de Claude Code con el `usage` de un mensaje."""
    uso = {
        "input_tokens": 0, "output_tokens": salida, "cache_read_input_tokens": lectura,
        "cache_creation_input_tokens": escritura_1h,
        "cache_creation": {"ephemeral_1h_input_tokens": escritura_1h, "ephemeral_5m_input_tokens": 0},
    }
    return json.dumps({"type": tipo, "timestamp": "2026-12-10T%s:00Z" % hora,
                       "message": {"id": id_mensaje, "model": modelo, "usage": uso}})


def escribir_registro(fichero: Path, lineas: list):
    fichero.parent.mkdir(parents=True, exist_ok=True)
    fichero.write_text("\n".join(lineas) + "\n", encoding="utf-8")


def test_cada_mensaje_cuenta_una_vez_aunque_aparezca_en_varias_lineas(tmp_path):
    escribir_registro(tmp_path / "sesion.jsonl", [linea("m1", "10:00", salida=5),
                                                  linea("m1", "10:00", salida=5)])
    mensajes = coste.leer_mensajes(tmp_path)
    assert len(mensajes) == 1
    assert mensajes[0]["tokens"]["salida"] == 5


def test_ignora_lo_que_no_es_un_mensaje_del_modelo(tmp_path):
    escribir_registro(tmp_path / "sesion.jsonl", [linea("u1", "10:00", salida=5, tipo="user"),
                                                  linea("s1", "10:00", salida=5, modelo="<synthetic>"),
                                                  "esto no es json pero menciona \"usage\""])
    assert coste.leer_mensajes(tmp_path) == []


def test_lee_tambien_los_registros_de_los_subagentes(tmp_path):
    escribir_registro(tmp_path / "sesion.jsonl", [linea("m1", "10:00", salida=5)])
    escribir_registro(tmp_path / "sesion" / "subagents" / "revisor.jsonl",
                      [linea("m2", "10:05", salida=7, modelo="claude-sonnet-5-5")])
    modelos = []
    for mensaje in coste.leer_mensajes(tmp_path):
        modelos.append(mensaje["modelo"])
    assert sorted(modelos) == ["claude-opus-5-5", "claude-sonnet-5-5"]


def test_solo_suma_los_mensajes_dentro_de_la_ventana(tmp_path):
    escribir_registro(tmp_path / "sesion.jsonl", [linea("antes", "09:00", salida=100),
                                                  linea("dentro", "10:30", salida=5),
                                                  linea("despues", "12:00", salida=100)])
    totales = coste.sumar(coste.leer_mensajes(tmp_path), momento("10:00"), momento("11:00"))
    assert totales["claude-opus-5-5"]["salida"] == 5


def test_el_coste_api_aplica_el_precio_de_cada_tipo_de_token():
    """Opus 5.5: salida 20 USD, escritura de cache a 1 h 8 USD y lectura 0,20 USD por millon."""
    tokens = {"entrada": 0, "salida": MILLON, "cache_5m": 0, "cache_1h": MILLON,
              "lectura_cache": 10 * MILLON}
    assert round(coste.coste_api({"claude-opus-5-5": tokens}), 2) == 20 + 8 + 2


def test_el_coste_real_reparte_la_cuota_pro_segun_el_peso_del_pr_en_el_mes(tmp_path):
    """Si el PR es la mitad del gasto del mes, le corresponde la mitad de los 20 USD."""
    escribir_registro(tmp_path / "sesion.jsonl", [linea("pr", "10:00", salida=MILLON),
                                                  linea("otro", "15:00", salida=MILLON)])
    mensajes = coste.leer_mensajes(tmp_path)
    medida = coste.medir(mensajes, momento("09:00"), momento("11:00"))
    assert medida["coste_api_usd"] == 20.0
    assert medida["coste_real_pro_usd"] == 10.0


def test_el_bloque_para_el_pr_tiene_las_lineas_que_lee_el_paquete_de_evidencia(tmp_path):
    escribir_registro(tmp_path / "sesion.jsonl", [linea("m1", "10:00", salida=MILLON)])
    medida = coste.medir(coste.leer_mensajes(tmp_path), momento("09:00"), momento("11:00"))
    bloque = coste.bloque_markdown(medida)
    assert "- Tokens: 1000000" in bloque
    assert "- Coste equivalente API (USD): 20.00" in bloque


def test_la_carpeta_de_registros_sigue_el_nombre_que_usa_claude_code(monkeypatch):
    monkeypatch.setattr(coste, "RAIZ", Path("C:/Users/alguien/aula-seed"))
    assert coste.carpeta_de_registros().name == "C--Users-alguien-aula-seed"


def test_un_pr_que_cruza_de_mes_paga_una_parte_de_cada_cuota(tmp_path):
    """Noviembre: el PR es todo el gasto del mes (20 USD). Diciembre: la mitad (10 USD)."""
    lineas = [
        json.dumps({"type": "assistant", "timestamp": "2026-11-30T23:00:00Z",
                    "message": {"id": "nov", "model": "claude-opus-5-5",
                                "usage": {"output_tokens": MILLON}}}),
        linea("dic-pr", "01:00", salida=MILLON),
        linea("dic-otro", "15:00", salida=MILLON),
    ]
    escribir_registro(tmp_path / "sesion.jsonl", lineas)
    mensajes = coste.leer_mensajes(tmp_path)
    desde = datetime(2026, 11, 30, 22, 0, tzinfo=timezone.utc)
    hasta = momento("02:00")
    assert round(coste.coste_real_pro(mensajes, desde, hasta), 2) == 30.0
