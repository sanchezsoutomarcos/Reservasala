"""Enumeraciones del diagrama de clases: Rol y EstadoReserva."""

from enum import Enum


class Rol(str, Enum):
    """Rol de un usuario dentro del sistema."""

    EMPLEADO = "EMPLEADO"
    ADMINISTRADOR = "ADMINISTRADOR"


class EstadoReserva(str, Enum):
    """Ciclo de vida de una reserva.

    PENDIENTE -> CONFIRMADA -> FINALIZADA
                     |
                     +------> CANCELADA
    """

    PENDIENTE = "PENDIENTE"
    CONFIRMADA = "CONFIRMADA"
    CANCELADA = "CANCELADA"
    FINALIZADA = "FINALIZADA"
