"""Capa de dominio de ReservaSala: clases del diagrama de clases (Entrega 1)."""

from reservasala.dominio.edificio import Edificio
from reservasala.dominio.enums import EstadoReserva, Rol
from reservasala.dominio.equipamiento import Equipamiento
from reservasala.dominio.excepciones import (
    CapacidadExcedidaError,
    CredencialesInvalidasError,
    DatosInvalidosError,
    DemasiadosIntentosError,
    EmailYaRegistradoError,
    OperacionNoPermitidaError,
    PermisoDenegadoError,
    RecursoNoEncontradoError,
    ReservaSalaError,
    SalaNoDisponibleError,
    ServicioNoDisponibleError,
    TokenInvalidoError,
    UsuarioInactivoError,
)
from reservasala.dominio.notificacion import INotificador, Notificacion, NotificadorEmail
from reservasala.dominio.reserva import Reserva
from reservasala.dominio.sala import Sala
from reservasala.dominio.servicio_autenticacion import ServicioAutenticacion
from reservasala.dominio.token import Token
from reservasala.dominio.usuario import Administrador, Empleado, Usuario, crear_usuario_por_rol

__all__ = [
    "Administrador",
    "CapacidadExcedidaError",
    "CredencialesInvalidasError",
    "DatosInvalidosError",
    "DemasiadosIntentosError",
    "Edificio",
    "EmailYaRegistradoError",
    "Empleado",
    "Equipamiento",
    "EstadoReserva",
    "INotificador",
    "Notificacion",
    "NotificadorEmail",
    "OperacionNoPermitidaError",
    "PermisoDenegadoError",
    "RecursoNoEncontradoError",
    "Reserva",
    "ReservaSalaError",
    "Rol",
    "Sala",
    "SalaNoDisponibleError",
    "ServicioAutenticacion",
    "ServicioNoDisponibleError",
    "Token",
    "TokenInvalidoError",
    "Usuario",
    "UsuarioInactivoError",
    "crear_usuario_por_rol",
]
