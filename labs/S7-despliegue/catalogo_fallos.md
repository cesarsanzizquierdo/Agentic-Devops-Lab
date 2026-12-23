# Catalogo de fallos

Fallos sencillos y realistas para inyectar en el entorno de incidentes. Cada sintoma se ha
comprobado en una copia desechable del repositorio: tests, endpoint y agente de triaje.

La sonda vigila `/salud` y `/expedientes/EST-0001`. Un fallo solo es apto para las rondas si
rompe el servicio y tambien los tests: asi la sonda lo detecta y el agente de triaje tiene algo que
diagnosticar.

| # | Fallo | Como se inyecta | Tests | Servicio | Triaje | Apto |
|---|---|---|---|---|---|---|
| 1 | Dato del plan corrupto | los creditos de una asignatura de `PLAN-2024.json` pasan a ser texto | de 3 a 40 fallan, segun la asignatura | 500 solo para los estudiantes con esa asignatura | regresion, pero senala codigo y no el dato | si, si afecta a EST-0001 |
| 2 | Regresion de tipo | un calculo devuelve `float` en lugar de `Decimal` | 6 fallan | 500 en `/expedientes` | regresion | si |
| 3 | Fichero ausente | falta un fichero de datos que se lee al arrancar | 3 errores | no arranca | error de entorno | si |
| 4 | Import roto | se renombra una funcion que otro modulo importa | 4 errores | no arranca | error de coleccion | si |
| 5 | Redondeo intermedio | se redondea cada asignatura en lugar de solo el final | **0 fallan** | 200, pero 7 de 500 medias cambian en 0,01 | verde | no: silencioso |
| 6 | Configuracion | el servicio arranca en otro puerto | 0 fallan | sin respuesta | verde | no: triaje no ve nada |

## Como se detecta cada uno

- **1 y 2.** La sonda marca `CAIDO /expedientes/EST-0001 -> 500` y `/salud` sigue en 200. El
  servicio esta vivo, pero falla una ruta. En `/metricas` suben los `errores_5xx` de
  `/expedientes/{estudiante_id}`, y en los logs aparece `"codigo": 500` con la traza del error.
  En el 1, un estudiante sin esa asignatura sigue funcionando: el fallo depende del dato.
- **3 y 4.** La sonda marca `CAIDO /salud -> sin respuesta`: el servicio no llega a arrancar. La
  causa esta en la salida de uvicorn, que muestra la excepcion al importar la aplicacion.
- **5.** Ni la sonda ni los tests lo ven: el servicio responde 200 con un valor que parece bueno.
  Rompe el invariante 1 de CLAUDE.md y moveria la ordenacion de becas. Que la suite no lo detecte
  es una carencia de los tests, anotada fuera de esta estacion.
- **6.** La sonda marca `sin respuesta` en todo, pero los tests estan en verde: el codigo esta
  bien. Es el tipo de fallo que si llegaria a Render, y con el triaje no avanzaria.

## Como se restaura

Se deshace el cambio en el entorno de incidentes y la sonda vuelve a marcar `SANO`. Con `--reload`,
uvicorn recarga solo. En produccion, lo equivalente es la reversion de `reversion.md`: primero se
restaura el servicio y despues se arregla la causa con un PR.
