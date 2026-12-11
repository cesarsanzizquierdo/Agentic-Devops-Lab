# Coste por criterio de aceptacion verificado

Tarea 5 de S6. Traduce los tokens a una unidad de negocio: **cuantos USD cuesta cada criterio de
aceptacion que queda cubierto por un test y verificado por el agente de conformidad**.

Cifras fijadas el 2026-12-11. Claude Code borra los registros antiguos, asi que volver a medir
mas adelante puede dar menos tokens.

## Metodo

| Paso | Como se hace |
|---|---|
| Tokens de cada PR | **medidos** en el registro local de Claude Code con `herramientas/coste_tokens_agentes.py` (sesion principal y subagentes, cada mensaje contado una vez) |
| Que tokens son de cada PR | **estimado**: los de la ventana que va desde el commit del que sale la rama hasta su ultimo commit |
| USD | **simulado**: precio publico de la API de Anthropic por millon de tokens, consultado el 2026-12-10 |
| Criterio verificado | el PR lo declara (`AULA_SPEC_ID` y `AULA_CRITERIOS`), tiene un test con `cubre:` y el agente de conformidad da "conforme" |
| Coste por criterio | USD del PR / criterios verificados. Si no hay ninguno, el coste es **de gobierno** y no se imputa a ningun criterio |

Precios usados (USD por millon de tokens). Todo el trabajo de S6 se hizo con Opus 5.5:

| Modelo | Entrada | Salida | Escritura de cache 5 min | Escritura de cache 1 h | Lectura de cache |
|---|---|---|---|---|---|
| claude-opus-5-5 | 4 | 20 | 5 | 8 | 0,20 |
| claude-sonnet-5-5 | 2 | 10 | 2,50 | 4 | 0,10 |
| claude-haiku-4-5 | 1 | 5 | 1,25 | 2 | 0,10 |

Para reproducir una cifra: `python herramientas/coste_tokens_agentes.py --merge <merge commit>`
para un PR mergeado, o `--desde <fecha> --hasta <fecha>` para un periodo.

## El caso con criterio verificado: PR #19

El #19 (S4a, 2026-11-09) declara `SPEC-002` y `CA-06`, y el agente respondio "conforme" (CA-06
con test, nada fuera de alcance). Es el unico PR del proyecto con un criterio verificado: los
demas son anteriores al agente de conformidad o no declaran spec.

| PR | Tokens | USD API | Criterios verificados | **Coste por criterio** |
|---|---|---|---|---|
| #19 `test: fijar el valor esperado del progreso de CA-06` | 13,4 M | 5,01 | 1 (SPEC-002/CA-06) | **5,01 USD** |

**El resultado depende de lo que se imputa.** Si se reparte la estacion S4a entera (97,8 M de
tokens, 46,65 USD) entre su unico criterio verificado, sale a 46,65 USD por criterio. Pero casi
todo ese gasto fue construir el agente de conformidad, que es gobierno y sirve para todos los PRs
posteriores. Por eso se imputa por PR y el gobierno se informa aparte.

## PRs de S6

Ningun PR de S6 implementa un criterio de aceptacion: todo el gasto es de gobierno.

| PR | Que hace | Tokens | USD API | Criterios verificados | Coste por criterio |
|---|---|---|---|---|---|
| #33 | base: finales de linea, hook y `conformidad_pr.yml` | 15,2 M | 10,73 (1) | 0 | no imputable (gobierno) |
| #34 | `evaluar_agentes.py` | 9,2 M | 5,07 | 0 | no imputable (gobierno) |
| #35 | `comprobar_manifiestos.py` | 2,5 M | 0,83 (2) | 0 | no imputable (gobierno) |
| #36 | informes de evaluacion | 2,6 M | 0,66 (2) | 0 | no imputable (gobierno) |
| #37 | manifiestos y gate | 4,9 M | 1,54 (2) | 0 | no imputable (gobierno) |
| #39 | autonomia | 12,6 M | 6,69 (3) | 0 | no imputable (gobierno) |
| #40 | coste en tokens | 30,8 M | 11,24 | 0 | no imputable (gobierno) |
| #41 | correcciones de la revision | 0,3 M | 0,14 (2) | 0 | no imputable (gobierno) |
| #42 | paquete de evidencia | 7,1 M | 3,95 | 0 | no imputable (gobierno) |
| **Suma de las ventanas** | | **85,2 M** | **40,85** | **0** | |

1. La ventana del #33 empieza el 2026-11-26, antes del sellado de S5: incluye 2,5 M de tokens
   (1,03 USD) del cierre de S5.
2. **Limite del metodo de ventanas.** Con ramas apiladas, un PR que se rebasa sobre `main` despues
   del merge del anterior recibe commits con fecha nueva, y su ventana se queda en minutos. Su
   trabajo cae en la ventana de otro PR o fuera de todas. El #41 es el caso extremo: 0,14 USD,
   porque su trabajo ya esta dentro de la ventana del #40.
3. La ventana del #39 incluye el PR #38 (el PR trampa del gate, 1,7 M y 0,42 USD), que se hizo
   en ese tiempo. Por eso el #38 no tiene fila propia.

**Total de la estacion**, desde el sellado de S5 (2026-11-30 14:38 UTC) hasta el merge del #42
(2026-12-11 11:15 UTC): **106,4 M de tokens y 47,91 USD**. Las ventanas de los PRs recogen
39,82 USD de ese total. Los 8,09 USD restantes (17 %) son el trabajo entre el ultimo commit de un
PR y su merge: preparar la descripcion, comprobar el CI y responder dudas. El reparto por PR es
una estimacion. El total de la estacion es la cifra fiable.

## Coste de construir y coste de operar

- **Construir** es lo medido arriba: los tokens de Claude Code mientras se desarrolla.
- **Operar** es lo que cuesta cada ejecucion del agente una vez construido. Conformidad, triaje,
  modernizacion y el coordinador son reglas fijas en Python, sin modelo: **0 tokens** por
  ejecucion. El agente de conformidad tarda unos 2 ms por PR dentro de un job de CI. Los
  subagentes `implementador` y `revisor` si usan modelo, y su consumo esta incluido en las cifras
  de arriba.

## Conclusiones

- **Un criterio verificado cuesta 5,01 USD** en el unico caso real (#19), a precio de API.
- **S6 cuesta 47,91 USD de gobierno**, unas 9,6 veces ese criterio, sin implementar ninguno. Es
  un coste fijo: se paga una vez y protege todos los PRs posteriores (manifiestos, gate,
  evaluaciones y paquete de evidencia).
- **Desde S6 la cifra es automatica.** Cada PR declara su bloque "## Coste" y el paquete de
  evidencia calcula el coste por criterio verificado, o lo marca como gobierno.
- **El coste real no es el de la API.** Este trabajo se hizo con la suscripcion Pro, que cuesta
  20 USD al mes. Como referencia, en noviembre el uso equivalia a 230,91 USD a precio de API,
  unas 11,5 veces la cuota. Para una entidad que paga por uso, la cifra que cuenta es la de la API.
