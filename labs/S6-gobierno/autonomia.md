# Autonomia de los agentes

Tarea 3 de S6: declarar el nivel de autonomia de cada agente e implementar el control tecnico que
lo hace cierto. El nivel se declara en `manifiestos/<agente>.yaml` (`nivel_autonomia`). Este
documento explica la escala y, para cada agente, que control le impide hacer mas de lo que dice
su nivel y que test lo demuestra.

## Escala

El repositorio no define los niveles. El verificador de S6 solo admite de N0 a N3 (N4 queda fuera
del laboratorio) y el validador de la plantilla exige N3 para `conformidad-spec`. La escala de
abajo es un **supuesto declarado**, pendiente de confirmar con el mentor (modulo 7 del itinerario):

| Nivel | Que hace el agente | Quien decide |
|---|---|---|
| N0 | no actua: todo lo hace una persona | la persona |
| N1 | sugiere: diagnostica o propone, sin cambiar nada | la persona, que ejecuta |
| N2 | actua, pero una persona aprueba o lanza cada accion | la persona, antes de actuar |
| N3 | actua solo dentro de unos limites, y la decision final es humana | la persona, al final |
| N4 | decide solo y su decision tiene efecto real | el agente. Fuera del laboratorio: ver `n4.md` |

## Nivel y control de cada agente

| Agente | Nivel | Que hace solo | Que necesita de una persona | Control tecnico |
|---|---|---|---|---|
| conformidad-spec | N3 | en cada PR emite su veredicto y lo publica como comentario | el merge | su workflow (`conformidad_pr.yml`) solo tiene `contents: read` y `pull-requests: write`, asi que no puede hacer push, aprobar ni mergear. Su check no es obligatorio: el merge lo decide y lo pulsa una persona |
| implementador | N2 | edita y ejecuta dentro de una sesion de Claude Code | cada permiso que pide Claude Code y el merge de su PR | su cabecera `tools`, y `.claude/settings.json`: `deny` en las rutas protegidas, `ask` en `.claude/`, CLAUDE.md y los workflows, y sin modo bypass. Ademas, el hook de rutas y la suite en verde antes de cada commit |
| coordinador-flotilla | N2 | crea los worktrees, lanza los tres agentes y graba el ciclo | lanzarlo | ningun workflow lo ejecuta. Graba el ciclo donde indica quien lo lanza (por defecto `labs/S4b-flotilla/ciclo/`) y crea los worktrees fuera del repositorio |
| triaje-pipeline | N1 | ejecuta los tests y clasifica los fallos | arreglar lo que diagnostica | solo puede pedir al servidor MCP las herramientas que declara su contrato (`agentes/flotilla/mcp.py`). Su contrato declara `escribe: []` |
| modernizacion-legado | N1 | analiza modulos y propone cambios | aplicar los cambios | solo lee los ficheros con `ast` y no escribe ninguno. Su contrato declara `escribe: []` |
| revisor | N1 | lee el diff y emite un veredicto | arreglar lo que critica | su cabecera `tools` solo le da `Read, Grep, Glob` |

## Tests que demuestran cada control

| Agente | Test |
|---|---|
| conformidad-spec | `tests/test_autonomia.py::test_conformidad_n3_su_workflow_solo_puede_leer_y_comentar` |
| implementador | `tests/test_subagentes.py::test_el_implementador_tiene_exactamente_sus_herramientas`, y en `tests/test_hooks.py`: `test_settings_prohibe_las_rutas_de_limites`, `test_settings_pregunta_antes_de_cambiar_las_reglas_del_agente` y `test_settings_prohibe_el_modo_bypass` |
| coordinador-flotilla | `tests/test_autonomia.py::test_coordinador_n2_ningun_workflow_lo_lanza` y `test_coordinador_n2_por_defecto_graba_en_la_carpeta_del_ciclo` |
| triaje-pipeline | `tests/test_agente_triaje.py::test_la_salida_cumple_el_contrato_y_solo_usa_sus_herramientas` |
| modernizacion-legado | `tests/test_autonomia.py::test_modernizacion_n1_propone_cambios_pero_no_toca_ningun_fichero` |
| revisor | `tests/test_subagentes.py::test_el_revisor_tiene_exactamente_sus_herramientas` |

## Por que el nivel no basta

Si alguien anadiera `Edit` a la cabecera del revisor, el manifiesto seguiria diciendo N1, pero
el revisor ya podria arreglar lo que critica. El control lo impide:
`test_el_revisor_tiene_exactamente_sus_herramientas` fallaria y el hook de tests bloquearia el
commit. Ademas, el `.md` del revisor tiene hash en su manifiesto, asi que el gate tambien
bloquearia el PR hasta volver a evaluarlo.

Un nivel declarado sin un control que lo haga cumplir es una promesa. Con el control y su test,
es un hecho comprobable en cada commit.
