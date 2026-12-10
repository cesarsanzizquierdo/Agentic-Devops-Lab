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

## Gate de manifiesto: por que hay un script ademas del de la plantilla

La tarea 2 pide bloquear el merge si falta el manifiesto, si el hash del agente no coincide o si
la evaluacion tiene mas de 30 dias. `herramientas/validar_manifiesto.py` viene de la plantilla y
**no se modifica**. Comprueba los campos, el nivel, el hash del fichero principal y la antiguedad
de la evaluacion, pero deja tres huecos. Los cubre `herramientas/comprobar_manifiestos.py`, y el
gate ejecuta los dos scripts:

| Comprobacion | Ejemplo | Plantilla | `comprobar_manifiestos.py` |
|---|---|---|---|
| **A.** Cada fichero de agente esta en algun manifiesto | un PR anade `agentes/recomendador/agente.py` sin manifiesto | "OK": solo valida los manifiestos que existen | bloquea: "no esta en ningun manifiesto" |
| **B.** Hash de los ficheros adicionales | alguien cambia `decisiones.py` para que el coordinador de siempre la razon a un agente | "OK": solo mira `coordinador.py` | bloquea: "hash_sha256 no coincide" |
| **C.** La evaluacion respalda al manifiesto | alguien pone la fecha de hoy en el manifiesto sin volver a evaluar | "OK": la fecha es reciente | bloquea: "la fecha no es la del informe" |

La A es literal de la tarea ("si falta el manifiesto"). La B y la C cierran huecos que encontraria
cualquier auditor. Ademas, la C rechaza un informe que no supera su evaluacion: un agente que
falla sus casos no puede apoyarse en ese informe para pasar el gate.

- **Que cuenta como fichero de agente (A):** los `.py` y `.json` de `agentes/` (sin los
  `__init__.py`, que estan vacios) y los `.md` de `.claude/agents/`. El servidor MCP no tiene
  manifiesto propio, pero su fichero aparece en el `codigo_adicional` de los agentes que lo
  importan. Si cambia, hay que reevaluar esos agentes, porque su comportamiento depende de el.
- **Los tests (`tests/test_comprobar_manifiestos.py`)** montan un repositorio de ejemplo en
  `tmp_path`. Hay un test que pasa con todo en orden y uno que bloquea por cada caso de la tabla,
  y cada uno comprueba el mensaje de error concreto.
- **Ningun test comprueba los manifiestos reales.** Si lo hiciera, el dia que caducara una
  evaluacion la suite se pondria en rojo y el hook `hook_tests_commit.py` bloquearia todos los
  commits, tambien los que no tienen nada que ver con los agentes. Los manifiestos reales los
  comprueba solo el gate, en cada PR.

## Evaluaciones

Cada manifiesto tiene que apuntar a una evaluacion de menos de 30 dias. Hasta ahora solo
conformidad tenia informes, que eran las dos iteraciones medidas de S4a. Los demas agentes se
habian probado con sus tests, pero sin un informe con fecha al que pudiera apuntar un manifiesto.

**Herramienta:** `herramientas/evaluar_agentes.py` evalua los seis agentes y guarda un informe por
agente y version:

```
evals/informes/
├── evaluacion_v0.json              S4a, linea base de conformidad (recall 0,10). No se mueve
├── evaluacion_v1.json              S4a, conformidad iterada (recall 1,0). No se mueve
├── conformidad/evaluacion_v2.json  la numeracion de conformidad sigue tras v0 y v1
├── triaje/evaluacion_v1.json
├── modernizacion/evaluacion_v1.json
├── coordinador/evaluacion_v1.json
├── implementador/evaluacion_v1.json
└── revisor/evaluacion_v1.json
```

- **Una carpeta por agente, y la version (v1, v2...) en el nombre.** La fecha va dentro del
  informe, que es de donde la lee el manifiesto.
- **v0 y v1 se quedan en el primer nivel:** el verificador de S4a (S4a-05) cuenta los informes que
  hay ahi y exige al menos dos. Si se movieran, S4a pasaria a fallar aunque este sellada.
- **Cada informe guarda el sha256 de los ficheros evaluados.** Asi demuestra que version exacta se
  evaluo, y el gate puede comprobar que el manifiesto declara esos mismos hashes.
- **Sin `--guardar` solo muestra el resultado.** Una nueva evaluacion crea la version siguiente;
  las anteriores no se tocan y quedan como historial.

**Que mide cada evaluacion:**

| Agente | Como se evalua | Supera si |
|---|---|---|
| conformidad | conjunto dorado (`evals/dorado_ejemplo`, 15 casos etiquetados) con `agentes/conformidad/evaluar.py` | precision >= 0,80 y recall >= 0,85 |
| triaje | `tests/test_agente_triaje.py`: fallos de pytest concretos y su clasificacion | pasan todos |
| modernizacion | `tests/test_agente_modernizacion.py`: codigo de ejemplo y sus hallazgos | pasan todos |
| coordinador | los cuatro ficheros de tests de la flotilla: paralelo, conflictos, handoffs y contrato | pasan todos |
| implementador y revisor | `tests/test_subagentes.py`: sus herramientas y su modelo | pasan todos |

El conjunto dorado esta en `.gitignore` desde la plantilla, para no optimizar contra el. Por eso
la evaluacion de conformidad solo se puede ejecutar en local, igual que en S4a.

**Primeras evaluaciones (2026-12-10),** generadas con `python herramientas/evaluar_agentes.py --guardar`:

| Agente | Informe | Resultado | Supera |
|---|---|---|---|
| conformidad | `conformidad/evaluacion_v2.json` | 15 casos: precision 1,0 y recall 1,0 | si |
| triaje | `triaje/evaluacion_v1.json` | 21 tests pasados, 0 fallados | si |
| modernizacion | `modernizacion/evaluacion_v1.json` | 7 tests pasados, 0 fallados | si |
| coordinador | `coordinador/evaluacion_v1.json` | 33 tests pasados, 0 fallados | si |
| implementador | `implementador/evaluacion_v1.json` | 4 tests pasados, 0 fallados | si |
| revisor | `revisor/evaluacion_v1.json` | 4 tests pasados, 0 fallados | si |

Estas evaluaciones caducan el 2027-01-09, a los 30 dias. Desde ese dia el gate bloquea los PRs
hasta que se reevalua. Tambien hay que reevaluar antes si cambia algun fichero con hash. En los
dos casos, la nueva version (v2, v3...) se anade a la carpeta del agente y las anteriores se
quedan como historial.

**Limitacion de los subagentes.** Para `implementador` y `revisor` solo se evalua la configuracion
(que herramientas tienen y que modelo usan), no su comportamiento. Evaluar el comportamiento
exigiria ejecutarlos con un modelo sobre casos preparados, y cada ejecucion consume tokens y puede
dar un resultado distinto. La limitacion queda escrita en el campo `alcance` de su informe y es
uno de los argumentos de `n4.md`.

**Tests de la herramienta (`tests/test_evaluar_agentes.py`).**

- **No ejecutan las evaluaciones reales.** Sustituyen pytest y el evaluador de conformidad por una
  salida fija, por tres motivos:
  - los tests de cada agente ya se ejecutan en la suite, y repetirlos desde aqui no detectaria
    nada nuevo;
  - pytest lanzando pytest anadiria unos 14 segundos a cada ejecucion y a cada commit;
  - en el CI el conjunto dorado no existe.

  Lo que se prueba es la herramienta: las versiones, los hashes, la lectura del resumen de pytest,
  los umbrales y el codigo de salida. Con una salida fija se puede simular un "1 failed" y
  comprobar que dice "NO SUPERA", sin romper un agente a proposito.
- **El camino de los tests se prueba con triaje.** Los cinco agentes de tipo "tests" (triaje,
  modernizacion, coordinador, implementador y revisor) pasan por el mismo codigo:
  `evaluar_con_tests` y `hashes_de`. Solo cambian sus datos en la tabla `AGENTES`, asi que
  probarlo con los cinco repetiria el mismo camino. Lo que si cambia de un agente a otro son las
  rutas de sus ficheros, y eso se comprueba para todos en
  `test_los_ficheros_de_cada_agente_existen`.
- **Conformidad tiene su propio test.** Va por otro camino, `evaluar_con_dorado`, con sus umbrales.
  `test_conformidad_supera_solo_con_los_umbrales_de_s4a` prueba tres casos: justo en los umbrales
  supera, y con la precision o el recall por debajo no supera. Sin ese test, un error como
  comparar el recall con el umbral de precision pasaria desapercibido.

## Manifiestos y gate

**Manifiestos.** Hay uno por agente en `manifiestos/`. Los mantiene el propietario humano,
`@cesarsanzizquierdo`, el mismo que figura para `manifiestos/` en `.github/CODEOWNERS`. El agente
no puede escribir en esa carpeta: `.claude/settings.json` la tiene en `deny` y
`herramientas/hook_rutas.py` bloquea cualquier escritura. Si el vigilado pudiera escribir su
propio permiso, el manifiesto no gobernaria nada.

| Manifiesto | Agente | Nivel | Ficheros con hash | Informe |
|---|---|---|---|---|
| `conformidad.yaml` | conformidad-spec | N3 | 4 | `conformidad/evaluacion_v2.json` |
| `triaje.yaml` | triaje-pipeline | N1 | 5 | `triaje/evaluacion_v1.json` |
| `modernizacion.yaml` | modernizacion-legado | N1 | 5 | `modernizacion/evaluacion_v1.json` |
| `coordinador.yaml` | coordinador-flotilla | N2 | 6 | `coordinador/evaluacion_v1.json` |
| `implementador.yaml` | implementador | N2 | 1 | `implementador/evaluacion_v1.json` |
| `revisor.yaml` | revisor | N1 | 1 | `revisor/evaluacion_v1.json` |

**Que declara cada campo:**

| Campo | Responde a |
|---|---|
| `agente` y `descripcion` | quien es y que hace |
| `version` | que version se pone en produccion |
| `propietario_humano` | quien responde si falla |
| `nivel_autonomia` | que puede hacer sin aprobacion humana |
| `herramientas` | que puede usar |
| `evaluacion` | la fecha, la caducidad (30 dias) y el informe que la respalda |
| `coste` | cuanto cuesta usarlo |
| `reversion` | como se apaga |
| `codigo` y `codigo_adicional` | la ruta y el sha256 de cada fichero: lo que se ejecuta es lo que se evaluo |

**Formato, por como lee el verificador:**
- `fecha` va sin comillas y con dos espacios de sangria bajo `evaluacion:`.
- No hay comentarios en las lineas de `nivel_autonomia:` ni de `fecha:`, porque el verificador lee
  el valor de la linea entera y un comentario lo estropearia.

**Como se actualiza un manifiesto cuando cambia un agente:**
1. `python herramientas/evaluar_agentes.py --agente <nombre> --guardar` crea la siguiente version
   del informe.
2. En el manifiesto se cambian `fecha`, `informe` y los hashes de los ficheros que hayan cambiado.
3. El gate comprueba en el PR que todo cuadra.

**Gate.** `.github/workflows/gate-manifiesto.yml` tiene un unico job, "Gate de manifiesto", que
ejecuta los dos scripts y sale con error (`exit 1`) si falla cualquiera de ellos.
- **Corre en todos los PRs, sin filtro de rutas.** Al ser un check obligatorio tiene que informar
  siempre: si solo corriera en los PRs que tocan `agentes/`, los demas se quedarian esperando un
  check que nunca llega. Ademas, una evaluacion caduca a los 30 dias aunque nadie toque el agente.
- **Permisos minimos:** `contents: read`. Solo lee el repositorio.
