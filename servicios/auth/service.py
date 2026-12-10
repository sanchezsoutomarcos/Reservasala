"""Lógica del microservicio de Autenticación y Usuarios.

Usa las clases del dominio (Usuario, Empleado, Administrador, ServicioAutenticacion)
y el repositorio SQLite propio del servicio.
"""

import logging
import threading
from datetime import datetime, timedelta, timezone

from reservasala.config import config
from reservasala.dominio import (
    Administrador,
    CredencialesInvalidasError,
    DatosInvalidosError,
    DemasiadosIntentosError,
    Empleado,
    PermisoDenegadoError,
    RecursoNoEncontradoError,
    ServicioAutenticacion,
    Token,
    TokenInvalidoError,
    Usuario,
    UsuarioInactivoError,
)
from servicios.auth.repositorio import RepositorioUsuarios

log = logging.getLogger("reservasala.auth")


class ControlIntentos:
    """Bloquea temporalmente un email tras varios inicios de sesión fallidos (fuerza bruta)."""

    def __init__(self, maximo: int, minutos_bloqueo: int):
        self._maximo = maximo
        self._bloqueo = timedelta(minutes=minutos_bloqueo)
        self._fallos: dict[str, tuple[int, datetime | None]] = {}
        self._cerrojo = threading.Lock()

    def comprobar(self, email: str) -> None:
        with self._cerrojo:
            _, bloqueado_hasta = self._fallos.get(email, (0, None))
            if bloqueado_hasta and datetime.now(timezone.utc) < bloqueado_hasta:
                minutos = int((bloqueado_hasta - datetime.now(timezone.utc)).total_seconds() // 60) + 1
                raise DemasiadosIntentosError(
                    f"Demasiados intentos fallidos. Inténtalo de nuevo en {minutos} min"
                )

    def registrar_fallo(self, email: str) -> None:
        with self._cerrojo:
            fallos, _ = self._fallos.get(email, (0, None))
            fallos += 1
            bloqueado_hasta = None
            if fallos >= self._maximo:
                bloqueado_hasta = datetime.now(timezone.utc) + self._bloqueo
                log.warning("Email %s bloqueado temporalmente por intentos fallidos", email)
                fallos = 0
            self._fallos[email] = (fallos, bloqueado_hasta)

    def limpiar(self, email: str) -> None:
        with self._cerrojo:
            self._fallos.pop(email, None)


class GestorUsuarios:
    """Casos de uso: registrarse, iniciar sesión, verificar token y gestionar usuarios."""

    def __init__(self, repositorio: RepositorioUsuarios, servicio_auth: ServicioAutenticacion):
        self._repo = repositorio
        self._auth = servicio_auth
        self._intentos = ControlIntentos(config.MAX_INTENTOS_LOGIN, config.MINUTOS_BLOQUEO_LOGIN)

    # RF01 - Registro (siempre como EMPLEADO: nadie puede auto-registrarse como administrador)
    def registrar(self, nombre: str, email: str, password: str, departamento: str = "") -> Empleado:
        empleado = Empleado(None, nombre, email, departamento=departamento)
        empleado.establecer_password(password)
        self._repo.guardar_nuevo(empleado)
        log.info("Nuevo empleado registrado: %s", empleado.email)
        return empleado

    # RF02 - Inicio de sesión: devuelve un Token JWT con el rol del usuario
    def iniciar_sesion(self, email: str, password: str) -> tuple[Token, Usuario]:
        email = (email or "").strip().lower()
        self._intentos.comprobar(email)
        usuario = self._repo.obtener_por_email(email)
        if usuario is None:
            self._intentos.registrar_fallo(email)
            raise CredencialesInvalidasError("Email o contraseña incorrectos")
        try:
            token = usuario.iniciar_sesion(password, self._auth)
        except CredencialesInvalidasError:
            self._intentos.registrar_fallo(email)
            raise
        self._intentos.limpiar(email)
        return token, usuario

    # Usado por el API Gateway en cada petición: firma + caducidad + cuenta activa
    def verificar(self, token: str) -> dict:
        datos = self._auth.verificar_token(token)
        usuario = self._repo.obtener_por_id(datos["id_usuario"])
        if usuario is None:
            raise TokenInvalidoError("El usuario del token ya no existe")
        if not usuario.activo:
            raise UsuarioInactivoError("La cuenta está desactivada")
        datos["rol"] = usuario.obtener_rol().value
        return datos

    def obtener(self, id_usuario: int) -> Usuario:
        usuario = self._repo.obtener_por_id(id_usuario)
        if usuario is None:
            raise RecursoNoEncontradoError(f"No existe el usuario {id_usuario}")
        return usuario

    def cambiar_password(self, id_usuario: int, actual: str, nueva: str) -> None:
        usuario = self.obtener(id_usuario)
        if not usuario.cambiar_password(actual, nueva):
            raise CredencialesInvalidasError("La contraseña actual no es correcta")
        self._repo.actualizar(usuario)

    def listar(self) -> list[Usuario]:
        return self._repo.listar()

    # RF11 - El administrador activa o desactiva cuentas
    def gestionar_usuario(self, id_admin: int, id_usuario: int, activo: bool) -> Usuario:
        admin = self.obtener(id_admin)
        if not isinstance(admin, Administrador):
            raise PermisoDenegadoError("Solo un administrador puede gestionar usuarios")
        usuario = self.obtener(id_usuario)
        admin.gestionar_usuario(usuario, activo)
        self._repo.actualizar(usuario)
        log.info("Usuario %s %s por %s", usuario.email, "activado" if activo else "desactivado", admin.email)
        return usuario

    # Datos iniciales: administrador (y un empleado de demostración)
    def crear_usuarios_iniciales(self) -> None:
        if self._repo.obtener_por_email(config.ADMIN_EMAIL) is None:
            admin = Administrador(None, config.ADMIN_NOMBRE, config.ADMIN_EMAIL, nivel_acceso=2)
            try:
                admin.establecer_password(config.ADMIN_PASSWORD)
            except DatosInvalidosError as error:
                raise RuntimeError(f"ADMIN_PASSWORD no cumple la política de contraseñas: {error}") from error
            self._repo.guardar_nuevo(admin)
            log.info("Administrador inicial creado: %s", admin.email)
        if config.SEED_DEMO and self._repo.obtener_por_email("ana@empresa.com") is None:
            self.registrar("Ana García", "ana@empresa.com", "Empleado123", "Marketing")
