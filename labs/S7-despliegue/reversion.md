# Reversion del despliegue

Como volver a la version anterior del servicio en Render si un despliegue sale mal.

## Que hay desplegado

- `GET <AULA_URL>/salud` devuelve `"version"`: el sha del commit de `main` cuya imagen se ejecuta.
  **Es la fuente de verdad.**
- En GitHub, **Environments → produccion** guarda el historial de despliegues. Ojo: en una
  reversion apunta el commit desde el que se lanzo el workflow (el ultimo de `main`), no la version
  que se desplego. Lo que corre lo dice `/salud`.
- Cada merge a `main` publica su imagen como `ghcr.io/cesarsanzizquierdo/agentic-devops-lab:<sha>`.
  Revertir es desplegar una imagen que ya existe, sin recompilar nada.

## Cuando revertir

- El job "Despliegue en Render" sale en rojo porque `/salud` no devuelve la version nueva.
- Despues de un despliegue aparecen errores: la sonda marca CAIDO, `/metricas` cuenta errores 5xx
  o hay lineas con `"codigo": 500` en los logs de Render.

Primero se restaura el servicio y despues se busca la causa. Restaurar no es arreglar.

## Opcion A (recomendada): workflow "Revertir despliegue"

1. Buscar el sha completo de la ultima version buena:
   ```
   git log --first-parent origin/main --format="%H %s" -5
   ```
2. En GitHub: **Actions → Revertir despliegue → Run workflow**, pegar el sha en `version` y
   pulsar **Run workflow**.
3. El workflow pide a Render esa imagen y espera hasta que `/salud` devuelve ese sha. En verde,
   la reversion esta hecha y queda registrada en el entorno `produccion`.

## Opcion B: rollback desde Render

Si GitHub no responde: en Render, **servicio → Deploys → Rollback** junto al ultimo despliegue
bueno. Render vuelve a la misma imagen exacta. Es igual de rapido, pero no queda registrado en
GitHub.

## Despues de revertir

- `main` sigue teniendo el commit defectuoso: se arregla con un PR normal, o con `git revert` en
  un PR. El merge de ese PR vuelve a desplegar `main` con la correccion.
- Hasta entonces no se mergea nada mas, porque cada merge despliega `main` entero.

## Limite

Solo se puede volver a versiones cuya imagen devuelve su sha en `/salud`, que son las publicadas
desde este cambio. Con una imagen anterior, la prueba de humo nunca veria su version y el workflow
saldria en rojo aunque el servicio funcionara.

## Prueba real (2026-12-23)

Con Render ejecutando `bebc46c` (merge del PR #46), se lanzo la opcion A dos veces desde Actions:

| Paso | Desde "Run workflow" hasta OK | Consultas a `/salud` |
|---|---|---|
| Ida a `fe81ae4` (merge del PR #45) | **81 s** | 4: tres veces `bebc46c` y a la cuarta `fe81ae4` |
| Vuelta a `bebc46c` | **41 s** | 3: dos veces `fe81ae4` y a la tercera `bebc46c` |

Al final, `/salud` devolvia `bebc46c`. Volver a una version anterior cuesta menos de minuto y
medio. La ida tardo mas porque el servicio acababa de despertar del plan gratuito.

**Dos hallazgos de la prueba:**
- El historial de Deployments apunta el commit del workflow y no la imagen desplegada: aclarado
  arriba.
- En el log del job todas las lineas salian con la misma hora, porque Python no vaciaba la salida
  hasta terminar. `desplegar.py` ahora escribe cada linea en cuanto la tiene.
