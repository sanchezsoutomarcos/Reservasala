"""Utilidades de fecha y hora.

Las reservas se guardan como fechas "naive" en la hora local de la empresa
(por defecto Europe/Madrid). Así un contenedor Docker en UTC sigue sabiendo
si una reserva "ya ha comenzado".
"""

from datetime import datetime
from zoneinfo import ZoneInfo

from reservasala.config import config

_ZONA = ZoneInfo(config.ZONA_HORARIA)


def ahora() -> datetime:
    """Fecha y hora actual en la zona horaria de la empresa, sin tzinfo y sin segundos."""
    return datetime.now(_ZONA).replace(tzinfo=None, second=0, microsecond=0)


def a_hora_local(fecha: datetime) -> datetime:
    """Convierte una fecha (con o sin zona horaria) a hora local naive, sin segundos."""
    if fecha.tzinfo is not None:
        fecha = fecha.astimezone(_ZONA).replace(tzinfo=None)
    return fecha.replace(second=0, microsecond=0)


def a_texto(fecha: datetime) -> str:
    """Formato ISO usado en la base de datos (ordenable como texto)."""
    return fecha.strftime("%Y-%m-%dT%H:%M:%S")


def desde_texto(texto: str) -> datetime:
    return datetime.fromisoformat(texto)


def formato_humano(fecha: datetime) -> str:
    """Ejemplo: 12/12/2026 10:00."""
    return fecha.strftime("%d/%m/%Y %H:%M")
