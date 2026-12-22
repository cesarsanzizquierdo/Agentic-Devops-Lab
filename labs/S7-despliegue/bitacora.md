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