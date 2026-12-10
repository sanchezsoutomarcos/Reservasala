"""Repositorio de notificaciones (base de datos propia del servicio de Notificaciones)."""

from reservasala.bd import BaseDatosSQLite
from reservasala.dominio import Notificacion
from reservasala.tiempo import a_texto, desde_texto


class RepositorioNotificaciones(BaseDatosSQLite):
    ESQUEMA = """
    CREATE TABLE IF NOT EXISTS notificaciones (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        destinatario TEXT NOT NULL,
        asunto       TEXT NOT NULL,
        mensaje      TEXT NOT NULL,
        fecha_envio  TEXT,
        canal        TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_notif_destinatario ON notificaciones (destinatario);
    """

    def __init__(self, directorio=None):
        super().__init__("notificaciones.db", directorio)

    def guardar(self, n: Notificacion, canal: str) -> Notificacion:
        with self.conexion() as con:
            cursor = con.execute(
                "INSERT INTO notificaciones (destinatario, asunto, mensaje, fecha_envio, canal) VALUES (?, ?, ?, ?, ?)",
                (n.destinatario, n.asunto, n.mensaje, a_texto(n.fecha_envio) if n.fecha_envio else None, canal),
            )
            n.id = cursor.lastrowid
        return n

    def listar(self, destinatario: str | None = None, limite: int = 100) -> list[tuple[Notificacion, str]]:
        consulta, parametros = "SELECT * FROM notificaciones", []
        if destinatario:
            consulta += " WHERE destinatario = ?"
            parametros.append(destinatario.lower())
        consulta += " ORDER BY id DESC LIMIT ?"
        parametros.append(limite)
        with self.conexion() as con:
            filas = con.execute(consulta, parametros).fetchall()
        return [
            (
                Notificacion(
                    f["id"], f["destinatario"], f["asunto"], f["mensaje"],
                    desde_texto(f["fecha_envio"]) if f["fecha_envio"] else None,
                ),
                f["canal"],
            )
            for f in filas
        ]
