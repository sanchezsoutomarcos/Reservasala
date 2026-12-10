"""Microservicio de Autenticación y Usuarios (puerto interno 8000 en Docker, 8001 en local).

Responsabilidades: registro, inicio de sesión, emisión y validación de tokens
JWT y control de acceso por rol (empleado o administrador).
"""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, status
from pydantic import BaseModel, EmailStr, Field

from reservasala.api import crear_app
from reservasala.dominio import Usuario
from reservasala.seguridad import (
    UsuarioAutenticado,
    requiere_admin,
    requiere_clave_interna,
    servicio_auth,
    usuario_actual,
)
from servicios.auth.repositorio import RepositorioUsuarios
from servicios.auth.service import GestorUsuarios

gestor = GestorUsuarios(RepositorioUsuarios(), servicio_auth)


@asynccontextmanager
async def ciclo_de_vida(_: FastAPI):
    gestor.crear_usuarios_iniciales()  # administrador inicial (+ empleado de demo)
    yield


app = crear_app(
    "auth",
    "ReservaSala · Servicio de Autenticación",
    "Registro, inicio de sesión y emisión/validación de tokens JWT.",
    lifespan=ciclo_de_vida,
)


# ----------------------------- Esquemas ----------------------------------- #
class RegistroIn(BaseModel):
    nombre: str = Field(min_length=2, max_length=80, examples=["Pedro López"])
    email: EmailStr = Field(examples=["pedro@empresa.com"])
    password: str = Field(min_length=8, max_length=72, examples=["Empleado123"])
    departamento: str = Field(default="", max_length=60, examples=["Ventas"])


class LoginIn(BaseModel):
    email: EmailStr = Field(examples=["ana@empresa.com"])
    password: str = Field(min_length=1, max_length=72, examples=["Empleado123"])


class UsuarioOut(BaseModel):
    id: int
    nombre: str
    email: str
    rol: str
    activo: bool
    departamento: str | None = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expira_en_segundos: int
    rol: str
    usuario: UsuarioOut


class CambioPasswordIn(BaseModel):
    actual: str = Field(min_length=1, max_length=72)
    nueva: str = Field(min_length=8, max_length=72)


class ActivoIn(BaseModel):
    activo: bool


class VerificarIn(BaseModel):
    token: str


class VerificadoOut(BaseModel):
    id_usuario: int
    email: str
    nombre: str
    rol: str


def _salida(usuario: Usuario) -> UsuarioOut:
    return UsuarioOut(**usuario.to_dict())


# ----------------------------- Endpoints ---------------------------------- #
@app.post("/auth/registro", response_model=UsuarioOut, status_code=status.HTTP_201_CREATED,
          tags=["autenticación"], summary="RF01 · Registrarse como empleado (público)")
def registrar(datos: RegistroIn):
    return _salida(gestor.registrar(datos.nombre, datos.email, datos.password, datos.departamento))


@app.post("/auth/login", response_model=TokenOut, tags=["autenticación"],
          summary="RF02 · Iniciar sesión y obtener el token JWT (público)")
def login(datos: LoginIn):
    token, usuario = gestor.iniciar_sesion(datos.email, datos.password)
    return TokenOut(
        access_token=token.valor,
        expira_en_segundos=token.segundos_restantes(),
        rol=usuario.obtener_rol().value,
        usuario=_salida(usuario),
    )


@app.get("/auth/yo", response_model=UsuarioOut, tags=["autenticación"], summary="Datos del usuario autenticado")
def yo(usuario: UsuarioAutenticado = Depends(usuario_actual)):
    return _salida(gestor.obtener(usuario.id))


@app.put("/auth/password", status_code=status.HTTP_204_NO_CONTENT, tags=["autenticación"],
         summary="Cambiar la contraseña propia")
def cambiar_password(datos: CambioPasswordIn, usuario: UsuarioAutenticado = Depends(usuario_actual)):
    gestor.cambiar_password(usuario.id, datos.actual, datos.nueva)


@app.get("/usuarios", response_model=list[UsuarioOut], tags=["usuarios (admin)"],
         summary="Listar usuarios (administrador)")
def listar_usuarios(_: UsuarioAutenticado = Depends(requiere_admin)):
    return [_salida(u) for u in gestor.listar()]


@app.patch("/usuarios/{id_usuario}/activo", response_model=UsuarioOut, tags=["usuarios (admin)"],
           summary="RF11 · Activar o desactivar una cuenta (administrador)")
def activar_usuario(id_usuario: int, datos: ActivoIn, admin: UsuarioAutenticado = Depends(requiere_admin)):
    return _salida(gestor.gestionar_usuario(admin.id, id_usuario, datos.activo))


# ------------------ Endpoint interno (solo para el API Gateway) ----------- #
@app.post("/internal/verificar", response_model=VerificadoOut, tags=["interno"],
          dependencies=[Depends(requiere_clave_interna)],
          summary="Valida un token: firma, caducidad y que la cuenta siga activa")
def verificar(datos: VerificarIn):
    return gestor.verificar(datos.token)
