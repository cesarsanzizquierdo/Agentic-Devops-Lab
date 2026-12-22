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