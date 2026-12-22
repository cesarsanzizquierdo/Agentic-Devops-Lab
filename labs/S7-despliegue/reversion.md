# Reversion del despliegue

Como volver a la version anterior del servicio en Render si un despliegue sale mal.

## Que hay desplegado

- `GET <AULA_URL>/salud` devuelve `"version"`: el sha del commit de `main` cuya imagen se ejecuta.
- En GitHub, **Environments → produccion** guarda el historial: cada despliegue con su commit.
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

## Prueba real

Pendiente: se hara cuando haya dos versiones desplegadas con `/salud` versionado.
