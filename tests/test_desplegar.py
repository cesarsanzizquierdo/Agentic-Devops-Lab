"""Tests de herramientas/desplegar.py, sin llamar a Render: la red se sustituye por funciones."""
import urllib.error

import pytest

from herramientas import desplegar

SHA = "fd9f7dd791e8c35761db21b00b28234d75672bf0"
HOOK = "https://api.render.com/deploy/srv-prueba?key=clave-secreta"


def test_la_url_de_despliegue_lleva_la_imagen_del_commit_codificada():
    url = desplegar.url_de_despliegue(HOOK, desplegar.IMAGEN, SHA)

    assert url == (HOOK + "&imgURL=ghcr.io%2Fcesarsanzizquierdo%2Fagentic-devops-lab%3A" + SHA)


def test_espera_hasta_que_salud_devuelve_la_version_nueva():
    respuestas = [None, "version-anterior", SHA]
    esperas = []

    llego = desplegar.esperar_version("https://aula.onrender.com", SHA, intentos=5,
                                      consultar=lambda url: respuestas.pop(0),
                                      dormir=esperas.append)

    assert llego is True
    assert len(esperas) == 2


def test_si_la_version_nueva_no_llega_a_tiempo_falla():
    esperas = []

    llego = desplegar.esperar_version("https://aula.onrender.com", SHA, intentos=3,
                                      consultar=lambda url: "version-anterior",
                                      dormir=esperas.append)

    assert llego is False
    assert len(esperas) == 2


def test_solo_acepta_el_sha_completo_del_commit():
    assert desplegar.es_sha(SHA)
    assert not desplegar.es_sha("fd9f7dd")
    assert not desplegar.es_sha("latest")


def test_nunca_abre_urls_que_no_sean_http(monkeypatch):
    with pytest.raises(ValueError):
        desplegar.comprobar_url("file:///etc/passwd")
    assert desplegar.version_desplegada("file:///etc") is None


def test_sin_hook_o_sin_url_no_despliega(monkeypatch):
    monkeypatch.delenv("RENDER_DEPLOY_HOOK", raising=False)
    monkeypatch.setenv("AULA_URL", "https://aula.onrender.com")

    assert desplegar.principal(["--version", SHA]) == 1


def test_si_render_rechaza_el_despliegue_no_imprime_la_clave_del_hook(monkeypatch, capsys):
    monkeypatch.setenv("RENDER_DEPLOY_HOOK", HOOK)
    monkeypatch.setenv("AULA_URL", "https://aula.onrender.com")

    def rechazar(url):
        raise urllib.error.HTTPError(url, 400, "Bad Request", {}, None)

    monkeypatch.setattr(desplegar, "pedir_despliegue", rechazar)

    assert desplegar.principal(["--version", SHA]) == 1
    salida = capsys.readouterr().out
    assert "400" in salida
    assert "clave-secreta" not in salida
