# ==========================================
# Etapa 1: Builder
# ==========================================
FROM python:3.11-slim AS builder

WORKDIR /app

COPY requirements* pyproject* ./
COPY src/ ./src/

RUN pip install --user --no-cache-dir fastapi uvicorn pydantic

# Expedientes sinteticos: se generan aqui y viajan dentro de la imagen, no en el repositorio
# (datos/expedientes_sinteticos.json esta en .gitignore). El generador es determinista.
COPY herramientas/generar_corpus.py ./herramientas/
COPY datos/planes/ ./datos/planes/
RUN python herramientas/generar_corpus.py

# ==========================================
# Etapa 2: Runtime (Imagen OCI final)
# ==========================================
FROM python:3.11-slim

WORKDIR /app

COPY --from=builder /root/.local /root/.local
COPY src/ ./src/
COPY --from=builder /app/datos/ ./datos/

# Version de la imagen (el sha del commit), que devuelve /salud. La pasa el CI con --build-arg.
ARG AULA_VERSION=local
ENV AULA_VERSION=$AULA_VERSION

ENV PATH=/root/.local/bin:$PATH
ENV PYTHONPATH=/app/src

EXPOSE 8000

CMD ["uvicorn", "aula.api.app:app", "--host", "0.0.0.0", "--port", "8000"]