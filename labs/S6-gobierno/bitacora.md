# Bitacora de S6

Registra controles probados, rechazos del pipeline y coste medido.

## Finales de linea y hashes

**Problema.** El gate compara el sha256 de cada fichero de agente con el que declara su manifiesto.
En este repositorio (Windows, `core.autocrlf=true` y sin `.gitattributes`) git guarda los ficheros
con LF, pero en el disco los escribe con CRLF. Por eso el mismo fichero daba dos hashes:

| `agentes/conformidad/agente.py` | sha256 (primeros 16 caracteres) |
|---|---|
| en el disco (CRLF) | `b5964c7c6fbae56f` |
| en git y en el CI (LF) | `e8d806fe4035e002` |

Con el hash del disco, el manifiesto fallaria en el CI. Con el de git, fallaria al validar en local.
Y en los dos casos sin que el codigo hubiera cambiado.

**Solucion.**

- **`.gitattributes`, en la raiz:** `text eol=lf` para `agentes/**`, `.claude/agents/*.md` y
  `herramientas/conformidad_pr.py`, que son todos los ficheros con hash en un manifiesto. La regla
  es que si un fichero nuevo entra en un manifiesto, se anade tambien aqui.
- **Los 15 ficheros se pasaron a LF en el disco una sola vez, sin cambiar su contenido.** Despues
  del cambio, el sha256 de cada uno en el disco es igual al de `git show HEAD:<fichero>` y
  `git diff` no muestra nada. El commit solo anade `.gitattributes`.
- **`herramientas/hook_formato.py` escribe con `newline="\n"`.** Antes usaba `write_text` sin ese
  argumento, que en Windows escribe CRLF. Por ejemplo, si al editar `agentes/triaje/agente.py`
  quedaba un espacio al final de una linea, el hook lo limpiaba y reescribia el fichero en CRLF.
  `git diff` no mostraba nada, pero el hash ya no coincidia con el del manifiesto. Lo cubre el test
  `tests/test_hooks.py::test_hook_formato_escribe_saltos_de_linea_lf`.

**Como comprobarlo:**

```
git ls-files --eol -- agentes .claude/agents herramientas/conformidad_pr.py   # w/lf en todos
Get-FileHash agentes\conformidad\agente.py                                    # el del manifiesto
```

## Nombres

- **`.github/workflows/conformidad.yml` pasa a llamarse `conformidad_pr.yml`.** Actua sobre el PR y
  hace pareja con `herramientas/conformidad_pr.py`, que es el script que ejecuta. Informa (publica
  el veredicto como comentario), pero no bloquea. El `name:` y el job no cambian.
- **Estos nombres se mantienen porque dependen de estaciones anteriores o del verificador:**
  - `.github/workflows/gate-manifiesto.yml`: S6-05 y S6-06 buscan ese nombre exacto. Un gate es un
    control que bloquea el merge si falla, como el gate de tamano de PR de `ci.yml`.
  - `evals/informes/evaluacion_v0.json` y `evaluacion_v1.json`: S4a-05 cuenta los informes que hay
    en el primer nivel de `evals/informes/`.
