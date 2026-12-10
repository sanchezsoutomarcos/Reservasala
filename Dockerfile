# =============================================================================
#  ReservaSala - Dockerfile
#
#  Un único Dockerfile parametrizado construye la imagen de CADA microservicio:
#  el argumento SERVICIO indica cuál (auth, salas, reservas, notificaciones o
#  gateway). Cada imagen contiene solo el paquete común "reservasala" y el código
#  de su propio servicio, y cada servicio se ejecuta en su propio contenedor.
#
#  Normalmente se usa a través de docker compose (levanta todo con un comando):
#      docker compose up --build
#
#  También se puede construir y lanzar un servicio suelto, por ejemplo:
#      docker build --build-arg SERVICIO=auth -t reservasala-auth .
#      docker run -p 8001:8000 reservasala-auth
# =============================================================================

FROM python:3.13-slim

ARG SERVICIO=gateway

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SERVICIO=${SERVICIO} \
    PORT=8000 \
    DATA_DIR=/data \
    ZONA_HORARIA=Europe/Madrid

WORKDIR /app

# 1) Dependencias primero: esta capa se reutiliza mientras no cambie requirements.txt
COPY requirements.txt .
RUN pip install -r requirements.txt

# 2) Código: paquete común + solo el microservicio de esta imagen
COPY reservasala/ ./reservasala/
COPY servicios/__init__.py ./servicios/__init__.py
COPY servicios/${SERVICIO}/ ./servicios/${SERVICIO}/

# 3) Seguridad: el proceso no se ejecuta como root
RUN useradd --create-home --uid 1000 reservasala \
    && mkdir -p /data \
    && chown -R reservasala:reservasala /data
USER reservasala

# Base de datos SQLite propia del servicio (volumen persistente)
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/salud', timeout=2)" || exit 1

CMD ["sh", "-c", "exec uvicorn servicios.${SERVICIO}.main:app --host 0.0.0.0 --port ${PORT}"]
