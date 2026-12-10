"""Configuración centralizada a partir de variables de entorno.

Cada microservicio lee aquí sus parámetros. En Docker los valores llegan
desde docker-compose.yml; en local se usan los valores por defecto.
"""

import os
from pathlib import Path


def _bool(nombre: str, por_defecto: bool) -> bool:
    valor = os.getenv(nombre)
    if valor is None:
        return por_defecto
    return valor.strip().lower() in ("1", "true", "si", "sí", "yes", "on")


class Config:
    """Parámetros de configuración del sistema (se leen al importar)."""

    # --- Seguridad (JWT) ---
    JWT_SECRET: str = os.getenv("JWT_SECRET", "clave-de-desarrollo-cambiar-en-produccion-1234567890")
    JWT_ALGORITMO: str = os.getenv("JWT_ALGORITMO", "HS256")
    JWT_MINUTOS_EXPIRACION: int = int(os.getenv("JWT_MINUTOS_EXPIRACION", "30"))  # RNF01
    JWT_EMISOR: str = "reservasala-auth"

    # Clave compartida para las llamadas internas entre microservicios
    INTERNAL_API_KEY: str = os.getenv("INTERNAL_API_KEY", "clave-interna-de-desarrollo")

    # --- URLs de los microservicios ---
    AUTH_URL: str = os.getenv("AUTH_URL", "http://127.0.0.1:8001")
    SALAS_URL: str = os.getenv("SALAS_URL", "http://127.0.0.1:8002")
    RESERVAS_URL: str = os.getenv("RESERVAS_URL", "http://127.0.0.1:8003")
    NOTIFICACIONES_URL: str = os.getenv("NOTIFICACIONES_URL", "http://127.0.0.1:8004")
    TIMEOUT_HTTP: float = float(os.getenv("TIMEOUT_HTTP", "5"))

    # --- Persistencia (una base de datos por microservicio) ---
    DATA_DIR: Path = Path(os.getenv("DATA_DIR", str(Path(__file__).resolve().parent.parent / "data")))

    # --- Usuario administrador inicial ---
    ADMIN_EMAIL: str = os.getenv("ADMIN_EMAIL", "admin@reservasala.com")
    ADMIN_PASSWORD: str = os.getenv("ADMIN_PASSWORD", "Admin1234")
    ADMIN_NOMBRE: str = os.getenv("ADMIN_NOMBRE", "Administrador")

    # Datos de demostración (edificios, salas y un empleado de prueba)
    SEED_DEMO: bool = _bool("SEED_DEMO", True)

    # --- Correo (servicio de notificaciones) ---
    SMTP_HOST: str | None = os.getenv("SMTP_HOST") or None  # sin valor -> modo simulado
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "1025"))
    SMTP_REMITENTE: str = os.getenv("SMTP_REMITENTE", "no-reply@reservasala.com")

    # Zona horaria de la empresa (las horas de las reservas son locales)
    ZONA_HORARIA: str = os.getenv("ZONA_HORARIA", "Europe/Madrid")

    # Seguridad de inicio de sesión: bloqueo tras varios intentos fallidos
    MAX_INTENTOS_LOGIN: int = int(os.getenv("MAX_INTENTOS_LOGIN", "5"))
    MINUTOS_BLOQUEO_LOGIN: int = int(os.getenv("MINUTOS_BLOQUEO_LOGIN", "5"))


config = Config()
