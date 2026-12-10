"""Seguridad compartida por los microservicios (Práctica 4).

- usuario_actual: dependencia FastAPI que exige un token JWT válido (RNF01).
- requiere_admin / requiere_empleado: control de acceso por rol (RNF03).
- requiere_clave_interna: protege los endpoints /internal/* que solo usan
  otros microservicios (nunca el cliente: el gateway los bloquea).

Cada servicio vuelve a verificar el token aunque ya lo haya validado el
API Gateway: es la idea de "defensa en profundidad" / zero trust.
"""

import hmac
from dataclasses import dataclass

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from reservasala.config import config
from reservasala.dominio import PermisoDenegadoError, Rol, ServicioAutenticacion, TokenInvalidoError

servicio_auth = ServicioAutenticacion(
    config.JWT_SECRET,
    algoritmo=config.JWT_ALGORITMO,
    minutos_expiracion=config.JWT_MINUTOS_EXPIRACION,
    emisor=config.JWT_EMISOR,
)

esquema_bearer = HTTPBearer(auto_error=False, description="Token JWT obtenido en POST /auth/login")


@dataclass(frozen=True)
class UsuarioAutenticado:
    """Datos del usuario extraídos del token JWT."""

    id: int
    email: str
    nombre: str
    rol: Rol
    token: str

    @property
    def es_admin(self) -> bool:
        return self.rol == Rol.ADMINISTRADOR


def usuario_actual(
    credenciales: HTTPAuthorizationCredentials | None = Depends(esquema_bearer),
) -> UsuarioAutenticado:
    if credenciales is None or credenciales.scheme.lower() != "bearer":
        raise TokenInvalidoError("No autenticado: falta la cabecera 'Authorization: Bearer <token>'")
    datos = servicio_auth.verificar_token(credenciales.credentials)
    return UsuarioAutenticado(
        id=datos["id_usuario"],
        email=datos["email"],
        nombre=datos["nombre"],
        rol=Rol(datos["rol"]),
        token=credenciales.credentials,
    )


def requiere_admin(usuario: UsuarioAutenticado = Depends(usuario_actual)) -> UsuarioAutenticado:
    if usuario.rol != Rol.ADMINISTRADOR:
        raise PermisoDenegadoError("Solo un administrador puede realizar esta operación")
    return usuario


def requiere_empleado(usuario: UsuarioAutenticado = Depends(usuario_actual)) -> UsuarioAutenticado:
    if usuario.rol != Rol.EMPLEADO:
        raise PermisoDenegadoError("Esta operación es exclusiva de empleados")
    return usuario


def requiere_clave_interna(x_internal_key: str | None = Header(default=None)) -> None:
    """Solo los microservicios conocen la clave interna (comparación en tiempo constante)."""
    if not x_internal_key or not hmac.compare_digest(x_internal_key, config.INTERNAL_API_KEY):
        raise PermisoDenegadoError("Endpoint interno: acceso restringido a los microservicios")


__all__ = [
    "UsuarioAutenticado",
    "TokenInvalidoError",
    "requiere_admin",
    "requiere_clave_interna",
    "requiere_empleado",
    "servicio_auth",
    "usuario_actual",
]
