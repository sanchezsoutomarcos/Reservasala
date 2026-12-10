# =============================================================================
#  ReservaSala - Dockerfile
#
#  Un único Dockerfile parametrizado con el argumento SERVICIO:
#
#  · SERVICIO=todos (por defecto): los 5 servicios en UN contenedor. Sirve para
#    probarlo rápido, igual que en la Práctica 3:
#        docker build -t reservasala .
#        docker run -p 8000:8000 reservasala          ->  http://localhost:8000
#
#  · SERVICIO=auth | salas | reservas | notificaciones | gateway: la imagen de UN
#    microservicio, con solo su código. Es lo que usa docker-compose.yml para
#    ejecutar cada servicio en su propio contenedor (arquitectura de microservicios):
#        docker compose up --build
# =============================================================================

FROM python:3.13-slim

ARG SERVICIO=todos

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SERVICIO=${SERVICIO} \
    PORT=8000 \
    GATEWAY_HOST=0.0.0.0 \
    DATA_DIR=/data \
    ZONA_HORARIA=Europe/Madrid

WORKDIR /app

# 1) Dependencias primero: esta capa se reutiliza mientras no cambie requirements.txt
COPY requirements.txt .
RUN pip install -r requirements.txt

# 2) Código: paquete común + microservicios
COPY reservasala/ ./reservasala/
COPY servicios/ ./servicios/
COPY run_local.py .

# En la imagen de un solo microservicio se deja únicamente el código de ese servicio
RUN python -c "import os, pathlib, shutil; s = os.environ['SERVICIO']; \
[shutil.rmtree(d) for d in pathlib.Path('servicios').iterdir() if d.is_dir() and s != 'todos' and d.name != s]; \
s != 'todos' and pathlib.Path('run_local.py').unlink()"

# 3) Seguridad: el proceso no se ejecuta como root
RUN useradd --create-home --uid 1000 reservasala \
    && mkdir -p /data \
    && chown -R reservasala:reservasala /data
USER reservasala

# Bases de datos SQLite (volumen persistente)
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/salud', timeout=2)" || exit 1

CMD ["sh", "-c", "if [ \"$SERVICIO\" = todos ]; then exec python run_local.py; else exec uvicorn servicios.${SERVICIO}.main:app --host 0.0.0.0 --port ${PORT}; fi"]
