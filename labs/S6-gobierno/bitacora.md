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
no puede escribir en esa carpeta con las herramientas de edicion de Claude Code (Edit, Write...):
`.claude/settings.json` la tiene en `deny` y `herramientas/hook_rutas.py` bloquea esas escrituras.
Una escritura por Bash no la para ni el `deny` ni el hook: depende de que Claude Code pida permiso
para ese comando (ver "Limites conocidos"). Si el vigilado pudiera escribir su propio permiso, el
manifiesto no gobernaria nada.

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

## Prueba del gate: un PR que debia quedar bloqueado (#38)

Un gate que nunca ha rechazado nada no esta verificado. Por eso se abrio a proposito un PR que
el gate tenia que bloquear, y se comprobo que lo bloqueaba.

**1. El check pasa a ser obligatorio.** Al revisar la proteccion de `main` (por la API publica de
GitHub) se vio que **no habia ningun check obligatorio** (`required_status_checks.contexts: []`).
Un PR con el CI en rojo se podia mergear, y el gate solo habria avisado. Se configuro en
**Settings → Branches → regla de `main` → "Require status checks to pass before merging"**:

| Check | Obligatorio |
|---|---|
| Gate de manifiesto | si, el de S6 |
| Gate de tamano de PR | si |
| Pruebas unitarias y cobertura | si |
| Validar Conventional Commits | si |
| Veredicto del agente de conformidad | no: informa, no bloquea (N3) |
| Build y publicacion de imagen OCI | no |

"Require branches to be up to date before merging" se dejo sin marcar, porque con ramas apiladas
obligaria a actualizar cada PR antes del merge. La API confirma la regla: `enforcement_level:
everyone`, con los cuatro checks. Los tres de `ci.yml` cumplen ademas lo que pedia S0 ("pipeline
en verde para poder mergear"), que hasta ahora no se aplicaba.

**2. El PR de prueba.** Rama `S6-trampa`, commit `c1f495f`: cambia una palabra de un comentario de
`agentes/triaje/agente.py` (linea 36: ", no el codigo" pasa a " y no el codigo") **sin actualizar**
`manifiestos/triaje.yaml` ni volver a evaluar el agente. El cambio es inofensivo a proposito: el
comportamiento del agente es identico, pero su codigo ya no es el que se evaluo. El gate protege la
version evaluada, no solo que el agente funcione.

**3. Resultado** (PR #38: https://github.com/cesarsanzizquierdo/Agentic-Devops-Lab/pull/38):

- **"Gate de manifiesto" en rojo**, marcado como "Required". El validador de la plantilla sale con
  `ERROR: triaje.yaml: hash_sha256 no coincide con agentes/triaje/agente.py`.
- **Los otros cinco checks en verde.** El cambio no rompe nada; lo que falla es el gobierno.
- **El merge esta bloqueado:** el boton "Merge pull request" sale desactivado, con el aviso
  "Merging is blocked due to failing merge requirements".

![PR 38: el gate de manifiesto en rojo y el merge bloqueado](labs\S6-gobierno\evidencia_gate_pr38_bloqueado.png)

Captura: `labs/S6-gobierno/evidencia_gate_pr38_bloqueado.png`.

**Un detalle del resultado.** El error lo da el validador de la plantilla, que es el que mira el
hash del fichero principal. `comprobar_manifiestos.py` no llego a ejecutarse en el CI: el primer
`|| exit 1` cortaba el paso. Ejecutado en local da OK, porque su comprobacion C compara el informe
con el manifiesto y ninguno de los dos cambio. Si el cambio hubiera sido en
`agentes/flotilla/mcp.py` (un fichero adicional de triaje), lo habria detectado su comprobacion B.
Desde la revision de mas abajo, el gate ejecuta siempre los dos scripts y falla si falla
cualquiera, asi se ven todos los errores a la vez.

**La imagen OCI se construye, pero no se publica.** En la captura, "Build y publicacion de imagen
OCI" aun se estaba ejecutando ("1 in progress"), y al terminar salio en verde aunque el gate
estuviera en rojo. Es lo esperado: los workflows son independientes y el gate no detiene a los
demas, sino que bloquea el merge. Ademas, en un PR ese job solo ejecuta `docker build` para
comprobar que el Dockerfile funciona. El login y la publicacion en GHCR solo se ejecutan con un push
a `main` (`if: github.event_name == 'push' && github.ref == 'refs/heads/main'` en `ci.yml`), y
la imagen construida en el PR se descarta con la maquina del CI. La cadena completa es: gate en
rojo → merge bloqueado → el codigo no llega a `main` → la imagen no se publica.

**4. Cierre.** El PR #38 se cerro sin mergear (close pull request). La rama `S6-trampa` se conserva
como evidencia: su commit no esta en `main` y el gate la seguiria bloqueando.

## Autonomia: el nivel y el control que lo hace cumplir

El detalle esta en `labs/S6-gobierno/autonomia.md`.

- **El nivel se declara en el manifiesto:** conformidad N3; implementador y coordinador N2;
  triaje, modernizacion y revisor N1.
- **La escala N0-N4 no la define el repositorio.** Se escribe como supuesto declarado, pendiente
  de confirmar con el mentor.
- **Cada nivel tiene un control tecnico y un test que lo demuestra.** Tres controles ya tenian
  test de estaciones anteriores (el contrato de triaje, las herramientas de los subagentes y los
  permisos de `.claude/settings.json`). Los tres que faltaban estan en `tests/test_autonomia.py`:
  - el workflow de conformidad solo puede leer y comentar;
  - ningun workflow lanza el coordinador;
  - modernizacion propone cambios pero no toca ningun fichero.
- **Ejemplo:** si alguien anadiera `Edit` al revisor, su manifiesto seguiria diciendo N1, pero
  `test_el_revisor_tiene_exactamente_sus_herramientas` fallaria y el hook de tests bloquearia el
  commit.

## Coste en tokens: que se mide, que se estima y que se simula

`herramientas/coste_tokens_agentes.py` calcula el coste de un PR con el registro local de Claude
Code (`~/.claude/projects/<proyecto>/`, la sesion principal y sus subagentes):

| Dato | Como se obtiene |
|---|---|
| Tokens | **medidos**: el `usage` de cada mensaje del modelo, contado una sola vez aunque aparezca en varias lineas, separado en entrada, salida, escritura de cache (5 min y 1 h) y lectura de cache |
| Que tokens son de cada PR | **estimado**: los de los mensajes entre el commit del que sale la rama y su ultimo commit |
| Coste equivalente API | **simulado**: tokens x precio publico por millon de cada modelo, lo que pagaria una empresa que paga por uso. Los precios estan en el script, con su fuente y fecha |

**Por que solo a precio de API, y no con la suscripcion Pro.** Con Pro se pagan 20 USD al mes
fijos: mientras no se llegue al limite de uso, un PR mas no cuesta nada. Se probo a repartir la
cuota segun la parte de cada PR en el gasto del mes, pero esa cifra no es estable: el PR 7 salio a
4,47 USD y una hora despues a 4,40, porque todo lo que se usa despues en el mismo mes reduce la
parte de los PRs anteriores. El coste equivalente API, en cambio, solo depende de los tokens del PR
y de los precios publicos, asi que no cambia. Como contexto: en noviembre el uso equivalia a
230,91 USD a precio de API, por los 20 USD de la cuota.

Ejemplo real: el PR #39 consumio 12,6 M de tokens (casi todo lectura de cache del contexto), es
decir, 6,69 USD a precio de API. Los agentes deterministas (conformidad, triaje, modernizacion y
coordinador) cuestan 0 tokens: no usan modelo.

Limite: el registro es local, asi que el CI no puede recalcularlo. El dato llega al PR en el bloque
"## Coste" de su descripcion, que genera el propio script.

## Revision de S6 a mitad de estacion y correcciones

Antes de las tareas 4 a 6 se paso el subagente `revisor` (Opus) sobre los PRs #33 a #39. Su
veredicto fue "aprobar con cambios". Lo que se hizo con cada hallazgo:

| Hallazgo | Que se hizo |
|---|---|
| El gate no limitaba los 30 dias: la plantilla lee `caducidad_dias` del manifiesto, y con 365 (o una fecha futura) la evaluacion no caducaba | **Arreglado** en `comprobar_manifiestos.py` (`comprobar_vigencia`), con un test para cada caso |
| En el CI, `comprobar_manifiestos.py` no se ejecutaba si fallaba la plantilla | **Arreglado**: el gate ejecuta siempre los dos scripts y falla si falla cualquiera |
| Frases que decian mas que el codigo: "main exige revision humana", "solo escribe en `ciclo/`", "el hook bloquea cualquier escritura" y "en el #38 comprobar da OK" | **Corregidas** en `autonomia.md` y en esta bitacora |
| Faltaban tests de algunos casos de error y otros detalles menores | Descartados por su poco valor en un proyecto de entrenamiento |

**Segunda revision** (sobre el script de coste y estas correcciones): "aprobar con cambios". Confirmo
que los arreglos anteriores resuelven lo senalado y encontro dos cosas en el script de coste:

| Hallazgo | Que se hizo |
|---|---|
| La lectura de cache de Opus 5.5 y Sonnet 5.5 no sigue el x0,1 habitual | **Correcto**: la referencia oficial da x0,05 (0,20 y 0,10 USD por millon). Se aclaro el comentario de los precios |
| El coste real de un PR que cruza de un mes a otro podia salir mayor que la cuota entera | **Arreglado** con un reparto mes a mes y despues **retirado**: el coste con la cuota Pro ya no se calcula (ver "Coste en tokens") |

**Limites conocidos.** Los que afectan al agente de conformidad se desarrollan en `n4.md`:
- Al coordinador le falta el hash de `agentes/mcp_aula/servidor.py`, que usa a traves de
  `contrato.py`: si cambia el servidor, el gate no obliga a reevaluarlo.
- El informe de evaluacion prueba coherencia, no autenticidad: se genera en local y se podria
  editar a mano en el mismo PR que el manifiesto.
- Un check en verde no caduca: un PR que salio en verde el dia 29 se puede mergear el dia 40.
- Las escrituras por Bash no las para ni el `deny` ni el hook de rutas.

## Paquete de evidencia por PR

En cada PR a main, `.github/workflows/evidencia_pr.yml` ejecuta pytest con cobertura, `bandit`
(seguridad del codigo) y `pip-audit` (vulnerabilidades conocidas de las dependencias), y
`herramientas/evidencia_pr.py` lo reune en una tabla con la conformidad y el coste. La tabla y el
artefacto estan en la pestana **Checks** del PR, en "Paquete de evidencia": el artefacto es un zip
(`evidencia-pr-<numero>`) con los ficheros de los que sale la tabla.

| Evidencia | De donde sale |
|---|---|
| Tests y cobertura | la ultima linea de pytest y el JSON de pytest-cov (`src/aula`) |
| Conformidad | el mismo agente que `conformidad_pr.yml`, importando sus funciones: `conformidad_pr.py` tiene hash y no se modifica |
| Seguridad | hallazgos de `bandit` por severidad y vulnerabilidades de `pip-audit` por paquete |
| Coste | el bloque "## Coste" de la descripcion, que genera `coste_tokens_agentes.py` |
| Coste por criterio | USD / criterios verificados (con test y PR "conforme"). Sin ninguno, es coste de gobierno y no se imputa |

**Informa, no bloquea**: bloquear por seguridad exige decidir antes que umbral es aceptable, y eso
lo decide la entidad. **Primer resultado** (2026-12-11): 271 tests en verde, 95,4 % de cobertura
(97,7 % en local, donde existe `datos/expedientes_sinteticos.json`, que esta en `.gitignore`),
`bandit` sin hallazgos altos ni medios y `pip-audit` con 8 vulnerabilidades conocidas en
`pytest` 8.3.5 y `starlette` 0.46.2 (llega con `fastapi`).

## Cierre de S6

| Tarea | Donde esta |
|---|---|
| 1. Manifiestos | `manifiestos/*.yaml`, uno por cada uno de los seis agentes |
| 2. Gate | `.github/workflows/gate-manifiesto.yml`, con `validar_manifiesto.py` y `comprobar_manifiestos.py`. Probado con el PR #38 |
| 3. Autonomia y su control | `autonomia.md` y `tests/test_autonomia.py` |
| 4. Paquete de evidencia | `.github/workflows/evidencia_pr.yml` y `herramientas/evidencia_pr.py` |
| 5. Coste por criterio verificado | `coste.md`, medido con `herramientas/coste_tokens_agentes.py` |
| 6. Argumento para N4 | `n4.md` |

**Verificador** (`python labs/S6-gobierno/verificar.py`, 2026-12-11): los 23 criterios en verde,
de S6-01 a S6-08.

**Coste de la estacion:** 106,4 M de tokens, 47,91 USD a precio de API, todo de gobierno: ningun
PR de S6 implementa un criterio de aceptacion. El unico criterio verificado del proyecto (#19)
costo 5,01 USD. Detalle en `coste.md`.

**Problemas y soluciones:**

| Problema | Solucion |
|---|---|
| El mismo fichero daba dos hashes: CRLF en el disco y LF en git | `.gitattributes` con LF y el hook de formato escribiendo LF |
| `main` no tenia ningun check obligatorio, asi que el gate solo habria avisado | cuatro checks obligatorios en la proteccion de `main` |
| La plantilla aceptaba `caducidad_dias: 365` o una fecha futura | `comprobar_vigencia` en `comprobar_manifiestos.py` |
| El coste repartiendo la cuota Pro cambiaba con cada uso posterior del mes | solo coste equivalente API |
| `conformidad_pr.py --salida` escribe la entrada del agente, no su veredicto | `evidencia_pr.py` importa sus funciones y llama al agente |
| Cobertura del 95,4 % en el CI y del 97,7 % en local | se informa la del CI. La diferencia es un fichero de datos que esta en `.gitignore` |
| En el PR #42 el veredicto de conformidad no se publico: dos `HTTP 504` de la API de GitHub | re-run sin cambios. Es el ejemplo de "fallar cerrado" de `n4.md` |
| Las ventanas de coste de los PRs rebasados se quedan en minutos | la cifra fiable es el total de la estacion (`coste.md`) |

**Pendientes:**
- Las evaluaciones caducan el 2027-01-09. Desde ese dia el gate bloquea los PRs hasta reevaluar.
- Actualizar `pytest` y `starlette` por las 8 vulnerabilidades de `pip-audit`.
- Confirmar con el mentor la escala N0-N4, que es un supuesto declarado.
