"""Repositorio de usuarios (base de datos propia del servicio de autenticación)."""

from reservasala.bd import BaseDatosSQLite
from reservasala.dominio import (
    Administrador,
    EmailYaRegistradoError,
    Empleado,
    Rol,
    Usuario,
    crear_usuario_por_rol,
)
from reservasala.tiempo import a_texto, ahora


class RepositorioUsuarios(BaseDatosSQLite):
    ESQUEMA = """
    CREATE TABLE IF NOT EXISTS usuarios (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre        TEXT    NOT NULL,
        email         TEXT    NOT NULL UNIQUE,
        password_hash TEXT    NOT NULL,
        rol           TEXT    NOT NULL CHECK (rol IN ('EMPLEADO', 'ADMINISTRADOR')),
        departamento  TEXT    NOT NULL DEFAULT '',
        nivel_acceso  INTEGER NOT NULL DEFAULT 1,
        activo        INTEGER NOT NULL DEFAULT 1,
        creado_en     TEXT    NOT NULL
    );
    """

    def __init__(self, directorio=None):
        super().__init__("auth.db", directorio)

    @staticmethod
    def _a_usuario(fila) -> Usuario:
        return crear_usuario_por_rol(
            fila["rol"],
            id=fila["id"],
            nombre=fila["nombre"],
            email=fila["email"],
            password_hash=fila["password_hash"],
            activo=bool(fila["activo"]),
            departamento=fila["departamento"],
            nivel_acceso=fila["nivel_acceso"],
        )

    def guardar_nuevo(self, usuario: Usuario) -> Usuario:
        if self.obtener_por_email(usuario.email) is not None:
            raise EmailYaRegistradoError(f"Ya existe una cuenta con el email {usuario.email}")
        with self.conexion() as con:
            cursor = con.execute(
                """INSERT INTO usuarios (nombre, email, password_hash, rol, departamento,
                                         nivel_acceso, activo, creado_en)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    usuario.nombre,
                    usuario.email,
                    usuario.password_hash,
                    usuario.obtener_rol().value,
                    usuario.departamento if isinstance(usuario, Empleado) else "",
                    usuario.nivel_acceso if isinstance(usuario, Administrador) else 1,
                    int(usuario.activo),
                    a_texto(ahora()),
                ),
            )
            usuario.id = cursor.lastrowid
        return usuario

    def obtener_por_email(self, email: str) -> Usuario | None:
        with self.conexion() as con:
            fila = con.execute("SELECT * FROM usuarios WHERE email = ?", (email.strip().lower(),)).fetchone()
        return self._a_usuario(fila) if fila else None

    def obtener_por_id(self, id_usuario: int) -> Usuario | None:
        with self.conexion() as con:
            fila = con.execute("SELECT * FROM usuarios WHERE id = ?", (id_usuario,)).fetchone()
        return self._a_usuario(fila) if fila else None

    def listar(self, rol: Rol | None = None) -> list[Usuario]:
        consulta, parametros = "SELECT * FROM usuarios", ()
        if rol is not None:
            consulta, parametros = consulta + " WHERE rol = ?", (rol.value,)
        with self.conexion() as con:
            filas = con.execute(consulta + " ORDER BY id", parametros).fetchall()
        return [self._a_usuario(f) for f in filas]

    def actualizar(self, usuario: Usuario) -> None:
        with self.conexion() as con:
            con.execute(
                "UPDATE usuarios SET nombre = ?, password_hash = ?, activo = ? WHERE id = ?",
                (usuario.nombre, usuario.password_hash, int(usuario.activo), usuario.id),
            )

    def contar(self) -> int:
        with self.conexion() as con:
            return con.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]
