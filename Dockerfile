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
#  Si se construye sin indicar SERVICIO, la imagen lleva los 5 servicios y los
#  arranca juntos en un solo contenedor (útil para probar rápido sin compose):
#      docker build -t reservasala .
#      docker run -p 8000:8000 reservasala
#
#  También se puede construir y lanzar un servicio suelto, por ejemplo:
#      docker build --build-arg SERVICIO=auth -t reservasala-auth .
#      docker run -p 8001:8000 reservasala-auth
# =============================================================================

FROM python:3.13-slim

ARG SERVICIO=todos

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

# 2) Código: paquete común + el microservicio de esta imagen
#    (con SERVICIO=todos se quedan los 5 y run_local.py, que los arranca)
COPY reservasala/ ./reservasala/
COPY servicios/ ./servicios/
COPY run_local.py .
RUN if [ "$SERVICIO" != "todos" ]; then \
        find servicios -mindepth 1 -maxdepth 1 -type d ! -name "$SERVICIO" -exec rm -rf {} + \
        && rm run_local.py; \
    fi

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

CMD ["sh", "-c", "if [ \"$SERVICIO\" = todos ]; then HOST_GATEWAY=0.0.0.0 exec python run_local.py; else exec uvicorn servicios.${SERVICIO}.main:app --host 0.0.0.0 --port ${PORT}; fi"]
