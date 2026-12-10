"""Excepciones del dominio.

Cada excepción lleva asociado el código HTTP con el que la API la devuelve,
de modo que la lógica de negocio no depende de FastAPI.
"""


class ReservaSalaError(Exception):
    """Error base de la aplicación."""

    codigo_http = 400

    def __init__(self, mensaje: str):
        super().__init__(mensaje)
        self.mensaje = mensaje


class DatosInvalidosError(ReservaSalaError):
    codigo_http = 422


class RecursoNoEncontradoError(ReservaSalaError):
    codigo_http = 404


class CredencialesInvalidasError(ReservaSalaError):
    codigo_http = 401


class TokenInvalidoError(ReservaSalaError):
    codigo_http = 401


class UsuarioInactivoError(ReservaSalaError):
    codigo_http = 403


class PermisoDenegadoError(ReservaSalaError):
    codigo_http = 403


class EmailYaRegistradoError(ReservaSalaError):
    codigo_http = 409


class SalaNoDisponibleError(ReservaSalaError):
    """La sala está ocupada en esa franja o está deshabilitada (RF05)."""

    codigo_http = 409


class CapacidadExcedidaError(ReservaSalaError):
    """El número de asistentes supera la capacidad de la sala (RF05)."""

    codigo_http = 422


class OperacionNoPermitidaError(ReservaSalaError):
    """Por ejemplo, modificar o cancelar una reserva que ya ha comenzado."""

    codigo_http = 409


class DemasiadosIntentosError(ReservaSalaError):
    codigo_http = 429


class ServicioNoDisponibleError(ReservaSalaError):
    """Otro microservicio no responde."""

    codigo_http = 503
