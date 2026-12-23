# MTTR de las dos rondas y retrospectiva

## Metodo

- **Estacion en solitario.** No hay escuadra: los fallos del catalogo (`catalogo_fallos.md`) los
  eligio e inyecto Claude Code en el entorno de incidentes, sin decir cual, y tambien acompano el
  diagnostico en las dos rondas. Por que en local y no en Render: ver la bitacora.
- **Entorno:** una copia de `main` (`bebc46c`) servida con `uvicorn --reload` en el puerto 8001.
- **Tres terminales:**
  1. **Servicio** (uvicorn): una linea de log JSON por peticion y, para cada error 500, la traza de
     Python con el fichero y la linea donde rompe.
  2. **Sonda** (`herramientas/sonda.py`): consulta `/salud` y `/expedientes/EST-0001` cada 10 s y
     apunta la hora exacta de cada caida y de cada recuperacion.
  3. **Diagnostico:** los tests y, en la ronda 2, el agente de triaje (`python -m agentes.triaje.agente`).

  Ademas, `GET /metricas` da las peticiones y los errores 5xx por ruta.
- **MTTR:** desde la inyeccion (T0) hasta que la sonda vuelve a marcar SANO (T3). T1 es la deteccion
  (primera linea CAIDO de la sonda) y T2 el momento en que se localiza el error en la traza.

## Ronda 1: sin el agente de triaje

**Fallo inyectado:** regresion de tipo (fallo 2 del catalogo). En `src/aula/reglas/media.py`,
`nota_media_ponderada` devolvia la media convertida a `float` en lugar de `Decimal`.

**Deteccion.** La sonda marco `CAIDO /expedientes/EST-0001 -> 500` a los 17 s, con `/salud` en
200: el servicio estaba vivo y fallaba una ruta. En `/metricas`, las 6 peticiones a
`/expedientes/{estudiante_id}` tenian error 5xx y el contador acababa de reiniciarse: el servicio se
habia reiniciado, y `--reload` solo reinicia cuando cambia un fichero `.py`.

**Diagnostico.** La traza de la terminal 1, leida de abajo arriba, terminaba en
`AttributeError: 'float' object has no attribute 'as_tuple'`, dentro de `formatear_decimal`
(`app.py`), al serializar `nota_media`. La nota media llegaba como `float`, contra el invariante 2
de CLAUDE.md. Siguiendo el valor hasta su origen se llego a `nota_media_ponderada`, que convertia el
resultado con `float(...)`.

**Hipotesis inicial y causa real.** La hipotesis inicial fue un dato del plan corrupto. La causa
real era una regresion de tipo en el calculo. La traza descarto la hipotesis: el error no venia de
los creditos, sino del tipo del resultado. Ademas, el reinicio del servicio apuntaba a un cambio en
el codigo.

**Resolucion.** Se elimino la conversion a `float`. Uvicorn recargo solo y la sonda volvio a SANO.

| Momento | Hora (UTC, 2026-12-23) | Que paso |
|---|---|---|
| T0 | 09:40:03 | inyeccion |
| T1 | 09:40:20 | la sonda marca `CAIDO /expedientes/EST-0001 -> 500` (17 s) |
| T2 | 09:44:19 | error localizado en la traza: `'float' object has no attribute 'as_tuple'` |
| | 09:49:36 | arreglo aplicado en `media.py` |
| T3 | 09:49:44 | la sonda marca SANO |

**MTTR: 9 min 41 s.**

## Ronda 2: con el agente de triaje

**Fallo inyectado:** dato del plan corrupto (fallo 1 del catalogo). En
`datos/planes/PLAN-2024.json`, los creditos de SIS101 pasaron de `6` a `"seis"`. El plan se lee al
arrancar, asi que el servicio se reinicio, como haria un despliegue.

**Deteccion.** La sonda marco `CAIDO /expedientes/EST-0001 -> 500` a los 6 s.

**Diagnostico.**
- La traza de la terminal 1 terminaba en `decimal.InvalidOperation: [ConversionSyntax]` al hacer
  `Decimal(asignatura_plan.creditos)` (`media.py`, linea 55): un dato de entrada no era numerico.
- El agente de triaje (terminal 3) dio tres tests en rojo:
  - dos como regresion de SPEC-001 (INV-01 e INV-02), con
    `TypeError: unsupported operand type(s) for +=: 'int' and 'str'`;
  - uno sin trazabilidad (la equivalencia con el legado).
- El patron era claro: tres caminos distintos fallaban por un texto donde va un numero, y lo unico
  que comparten es el plan. En el plan, SIS101 tenia los creditos escritos como texto.
- Los ficheros que el agente propuso tocar (`motor.py` y `dominio/`) eran codigo, que estaba bien:
  el agente relaciona fallos con codigo, no con datos.

**Hipotesis y causa real.** La hipotesis fue que a la funcion le llegaba un dato de otro tipo al
esperado. La causa real eran los creditos de SIS101 escritos como texto en el plan. La hipotesis
acerto el tipo de problema, y el patron del agente de triaje llevo hasta el dato concreto.

**Resolucion.** SIS101 volvio a tener 6 creditos y se reinicio el servicio: el plan solo se lee al
arrancar, asi que corregir el dato no bastaba. La sonda volvio a SANO.

| Momento | Hora (UTC, 2026-12-23) | Que paso |
|---|---|---|
| T0 | 09:55:58 | inyeccion |
| T1 | 09:56:04 | la sonda marca `CAIDO /expedientes/EST-0001 -> 500` (6 s) |
| T2 | 10:06:50 | error localizado en la traza: `InvalidOperation` al convertir los creditos |
| | 10:12:53 | salida del agente de triaje |
| | 10:14:44 | arreglo aplicado en el plan y reinicio del servicio |
| T3 | 10:14:51 | la sonda marca SANO |

**MTTR: 18 min 53 s.**

## Comparacion

| | Ronda 1 | Ronda 2 |
|---|---|---|
| Fallo | codigo: `float` en vez de `Decimal` | dato: creditos como texto |
| Detectar (T0 → T1) | 17 s | 6 s |
| Localizar el error (T1 → T2) | 4 min | 10 min 46 s |
| MTTR (T0 → T3) | **9 min 41 s** | **18 min 53 s** |
| Que llevo a la causa | la traza de uvicorn | la traza y el patron del agente de triaje |

## Retrospectiva

- **El agente de triaje no redujo el MTTR en este caso.** En la ronda 2 se tardo mas en localizar
  el error, y parte del tiempo se fue en preparar la terminal para lanzar el agente (cmd frente a
  PowerShell). El agente acerto el patron (un texto donde va un numero) pero no el fichero: senalo
  codigo y el fallo era un dato.
- **Lo que mas ayudo en las dos rondas fue la observabilidad:** la sonda detecto el fallo en
  segundos, `/metricas` confirmo que solo fallaba una ruta, y la traza de uvicorn, leida de abajo
  arriba, llevo directo al punto de rotura.
- **Restaurar no es arreglar.** En los dos casos se restauro deshaciendo el cambio. En produccion
  seria la reversion probada de `reversion.md`, en menos de minuto y medio, y despues el arreglo por PR.
- **Mejoras que salen de aqui:**
  - que el agente de triaje considere los ficheros de datos ademas del codigo;
  - una entrada del runbook con los comandos ya preparados para PowerShell;
  - apuntar la hipotesis al detectar el fallo, antes de abrir la traza, para poder contrastarla.

**Limites de la comparacion.** Es un incidente por ronda, con fallos distintos, y hay aprendizaje de
una ronda a otra: el MTTR no mide solo el efecto del agente. Ademas, la herramienta que inyecto los
fallos fue la misma que acompano el diagnostico, asi que los tiempos miden el procedimiento con
apoyo, no lo dificil que es descubrir un fallo desconocido. Las cifras son reales, pero no son una
estadistica.
