"""ServicioAutenticacion: emite y verifica tokens JWT (Práctica 4).

Dependencias del diagrama:
    - "autentica" Usuario  -> Usuario.iniciar_sesion() le pide el token
    - "crea" Token         -> generar_token() devuelve un objeto Token
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

import jwt

from reservasala.dominio.enums import Rol
from reservasala.dominio.excepciones import TokenInvalidoError
from reservasala.dominio.token import Token

if TYPE_CHECKING:
    from reservasala.dominio.usuario import Usuario


class ServicioAutenticacion:
    def __init__(
        self,
        clave_secreta: str,
        algoritmo: str = "HS256",
        minutos_expiracion: int = 30,
        emisor: str = "reservasala-auth",
    ):
        if not clave_secreta or len(clave_secreta) < 32:
            raise ValueError("La clave secreta JWT debe tener al menos 32 caracteres")
        self.__clave_secreta = clave_secreta
        self.__algoritmo = algoritmo
        self.__minutos_expiracion = minutos_expiracion
        self.__emisor = emisor

    @property
    def minutos_expiracion(self) -> int:
        return self.__minutos_expiracion

    def generar_token(self, u: Usuario) -> Token:
        """Crea un JWT firmado con el id, email, nombre y rol del usuario (RF02)."""
        emitido = datetime.now(timezone.utc)
        expiracion = emitido + timedelta(minutes=self.__minutos_expiracion)
        payload = {
            "sub": str(u.id),
            "email": u.email,
            "nombre": u.nombre,
            "rol": u.obtener_rol().value,
            "iss": self.__emisor,
            "iat": emitido,
            "exp": expiracion,
        }
        valor = jwt.encode(payload, self.__clave_secreta, algorithm=self.__algoritmo)
        return Token(valor, expiracion)

    def verificar_token(self, token: str) -> dict:
        """Comprueba firma, emisor y caducidad. Devuelve los datos del usuario del token."""
        if not token:
            raise TokenInvalidoError("Falta el token de acceso")
        try:
            datos = jwt.decode(
                token,
                self.__clave_secreta,
                algorithms=[self.__algoritmo],  # nunca se acepta "none" ni otro algoritmo
                issuer=self.__emisor,
                options={"require": ["exp", "iat", "sub", "iss"]},
            )
        except jwt.ExpiredSignatureError as error:
            raise TokenInvalidoError("El token ha caducado, vuelve a iniciar sesión") from error
        except jwt.InvalidTokenError as error:
            raise TokenInvalidoError("Token no válido") from error
        try:
            return {
                "id_usuario": int(datos["sub"]),
                "email": datos.get("email", ""),
                "nombre": datos.get("nombre", ""),
                "rol": Rol(datos.get("rol")).value,
                "exp": datos["exp"],
            }
        except (ValueError, KeyError) as error:
            raise TokenInvalidoError("Token con datos no válidos") from error
