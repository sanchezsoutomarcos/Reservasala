"""Clase Token: representa un token JWT emitido por el ServicioAutenticacion."""

from datetime import datetime, timezone


class Token:
    """Token de acceso JWT.

    Atributos privados (encapsulación):
        - valor: cadena JWT firmada
        - expiracion: fecha de caducidad (UTC)
    """

    def __init__(self, valor: str, expiracion: datetime):
        if not valor:
            raise ValueError("El token no puede estar vacío")
        if expiracion.tzinfo is None:
            expiracion = expiracion.replace(tzinfo=timezone.utc)
        self.__valor = valor
        self.__expiracion = expiracion

    @property
    def valor(self) -> str:
        return self.__valor

    @property
    def expiracion(self) -> datetime:
        return self.__expiracion

    def esta_expirado(self, ahora: datetime | None = None) -> bool:
        """True si el token ya ha caducado."""
        ahora = ahora or datetime.now(timezone.utc)
        if ahora.tzinfo is None:
            ahora = ahora.replace(tzinfo=timezone.utc)
        return ahora >= self.__expiracion

    def segundos_restantes(self) -> int:
        restante = (self.__expiracion - datetime.now(timezone.utc)).total_seconds()
        return max(0, int(restante))

    def __repr__(self) -> str:
        return f"Token(expira={self.__expiracion.isoformat()}, valor={self.__valor[:12]}...)"
