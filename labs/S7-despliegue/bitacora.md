# Bitacora de S7

Registra despliegues, fallos, hipotesis, recuperaciones y tiempos reales.

## Observabilidad

`src/aula/observabilidad.py`, sin dependencias nuevas:
- una linea de log JSON por peticion, que Render muestra en su panel de logs;
- `GET /metricas`, con peticiones, errores 5xx y latencia media por ruta, en memoria;
- `/salud` devuelve la version desplegada.

Las rutas que no existen se cuentan juntas como `(sin ruta)`: en una URL publica, los bots que
prueban `/wp-admin` o `/.env` harian crecer las metricas sin limite.

## Despliegue

**Flujo:** merge a `main` → tests → imagen `ghcr.io/...:<sha>` publicada → job "Despliegue en
Render" → Render ejecuta esa imagen → la prueba de humo espera hasta que `/salud` devuelve el sha.

- **Render no despliega solo** los servicios basados en imagen: el CI se lo pide con la deploy
  hook y el parametro `imgURL`, que indica la imagen exacta del commit.
- **La imagen se prueba antes del merge:** en cada PR el CI la arranca y comprueba `/salud` y un
  expediente. Los expedientes se generan dentro de la imagen y no estan en el repositorio.
- **Plan gratuito:** el servicio se duerme tras 15 minutos sin uso y tarda alrededor de un minuto
  en despertar, asi que la prueba de humo espera hasta 10 minutos.
- **Reversion:** `labs/S7-despliegue/reversion.md`.

**Donde vive cada dato:**

| Dato | Donde | Por que |
|---|---|---|
| Deploy hook | secret `RENDER_DEPLOY_HOOK` del entorno `produccion` | quien la tiene puede desplegar: no va en el codigo, no se imprime y, si se filtra, se regenera en Render |
| URL del servicio | variable `AULA_URL` del entorno `produccion` | es publica |
| `PORT=8000` | variable del servicio en Render | el contenedor escucha en el 8000 y Render usa el 10000 por defecto |

**Primer despliegue (2026-12-22 15:52 UTC, merge del PR #45):** el job pidio la imagen
`:fe81ae4...` y en el segundo intento `/salud` ya devolvia ese sha, unos 10 segundos despues.
`/expedientes/EST-0001` respondio con datos generados dentro de la imagen.

## Fallos inducidos: estacion en solitario

No hay escuadra en esta estacion, asi que no hay otro entorno en el que inyectar un fallo. El papel
de inyector lo hace el asistente (Claude Code): elige un fallo del catalogo
(`labs/S7-despliegue/catalogo_fallos.md`) y lo inyecta sin decir cual. La hipotesis inicial es la
primera sospecha al ver el sintoma, antes de conocer el fallo.

**Por que los fallos se inyectan en local y no en Render.** A Render solo llega lo que pasa el
pipeline. Un fallo que rompe tests no puede llegar a Render, porque los checks obligatorios bloquean
el merge. Solo llegaria un fallo de configuracion, como una variable de entorno mal puesta, y con
ese fallo el agente de triaje diria que los tests estan en verde: no ayudaria en la ronda 2, que es
la que lo mide. Ademas, cada intento de arreglo en Render tarda minutos entre construir y desplegar,
mas el minuto que tarda en despertar el plan gratuito, y el MTTR mediria sobre todo esperas.

**El entorno de incidentes** es una copia del repositorio fuera de OneDrive, con los expedientes
generados, que hace de servidor:

```
uvicorn aula.api.app:app --port 8001 --reload                      # el servicio (PYTHONPATH=src)
python herramientas\sonda.py --url http://localhost:8001 --salida sonda_rondaN.log
```

Con `--reload`, el fallo entra en cuanto se inyecta y el arreglo en cuanto se deshace. La sonda
apunta la hora de cada cambio de estado: de ahi salen los tiempos de cada ronda.

Una correccion que salio en la ronda 2: `--reload` solo vigila los ficheros `.py`. Un dato, como
el plan, se lee al arrancar, y cambiarlo no basta: hay que reiniciar el servicio, igual que en
produccion habria que volver a desplegar.

## Prueba de la reversion (2026-12-23)

Desde Actions, "Revertir despliegue" a `fe81ae4` tardo 81 s y la vuelta a `bebc46c`, 41 s.
Detalle y hallazgos en `reversion.md`.

## Rondas (2026-12-23)

Detalle completo en `mttr.md`.

| Ronda | Fallo inyectado | Como se encontro | Como se resolvio | MTTR |
|---|---|---|---|---|
| 1, sin triaje | `float` en lugar de `Decimal` en `nota_media_ponderada` | la sonda (500 en expedientes) y la traza de uvicorn (`'float' object has no attribute 'as_tuple'`) | se deshizo el `float(...)`; uvicorn recargo solo | 9 min 41 s |
| 2, con triaje | los creditos de SIS101 como texto en `PLAN-2024.json` | la traza (`InvalidOperation` al convertir creditos) y el patron de triaje (tres caminos con un `str` donde va un numero) | SIS101 volvio a 6 y se reinicio el servicio | 18 min 53 s |

En las dos rondas se trabajo con tres terminales: el servicio (logs JSON y trazas), la sonda y el
diagnostico (tests y, en la ronda 2, el agente de triaje), ademas de `/metricas`.

## Cierre de S7

| Tarea | Donde esta |
|---|---|
| 1. Despliegue con reversion | job "Despliegue en Render" en `ci.yml`, `revertir.yml`, `herramientas/desplegar.py` y `reversion.md` (reversion probada) |
| 2. Observabilidad | `src/aula/observabilidad.py`: logs JSON, `/metricas` y `/salud` con version |
| 3. Fallo del catalogo | `catalogo_fallos.md`; en solitario, el asistente hace de inyector |
| 4. Dos rondas | la ronda 1 sin triaje y la ronda 2 con triaje, en el entorno de incidentes, vigiladas por `herramientas/sonda.py` |
| 5. MTTR y retrospectiva | `mttr.md` |

Servicio: https://agentic-devops-aulaseed.onrender.com/salud

**Problemas y soluciones:**

| Problema | Solucion |
|---|---|
| Render no despliega solo los servicios basados en imagen | deploy hook con `imgURL`, llamada desde el CI |
| La imagen no llevaba expedientes (estan en `.gitignore`) | se generan en el build con `generar_corpus.py` |
| Los bots podrian hacer crecer las metricas sin limite | las rutas que no existen se cuentan juntas como `(sin ruta)` |
| El historial de Deployments engana en las reversiones | la fuente de verdad es `/salud` |
| El log del job salia con la misma hora en todas las lineas | `desplegar.py` vacia la salida linea a linea |
| `--reload` no vigila los datos | tras cambiar un dato se reinicia el servicio |

**Pendientes, fuera de S7:**
- Un test que detecte el redondeo por asignatura: hoy pasa la suite y cambia 7 de 500 medias
  (fallo 5 del catalogo).
- El agente de triaje no relaciona fallos con ficheros de datos.
- La imagen se ejecuta como root, con versiones sin fijar.
- Las acciones de los workflows no estan fijadas a un sha y usan Node 20, ya obsoleto.
- Las 8 vulnerabilidades de `pip-audit`, pendientes desde S6.