"""Repositorio de reservas (base de datos propia del servicio de Reservas)."""

from datetime import datetime

from reservasala.bd import BaseDatosSQLite
from reservasala.dominio import EstadoReserva, Reserva
from reservasala.tiempo import a_texto, ahora, desde_texto

_ACTIVAS = (EstadoReserva.PENDIENTE.value, EstadoReserva.CONFIRMADA.value)


class RepositorioReservas(BaseDatosSQLite):
    ESQUEMA = """
    CREATE TABLE IF NOT EXISTS reservas (
        id             INTEGER PRIMARY KEY AUTOINCREMENT,
        id_sala        INTEGER NOT NULL,   -- referencia al servicio de Salas (por id)
        nombre_sala    TEXT    NOT NULL,
        id_usuario     INTEGER NOT NULL,   -- referencia al servicio de Auth (por id)
        email_usuario  TEXT    NOT NULL,
        nombre_usuario TEXT    NOT NULL DEFAULT '',
        inicio         TEXT    NOT NULL,
        fin            TEXT    NOT NULL,
        motivo         TEXT    NOT NULL DEFAULT '',
        num_asistentes INTEGER NOT NULL CHECK (num_asistentes > 0),
        estado         TEXT    NOT NULL,
        creada_en      TEXT    NOT NULL,
        actualizada_en TEXT    NOT NULL,
        CHECK (fin > inicio)
    );
    CREATE INDEX IF NOT EXISTS idx_reservas_sala    ON reservas (id_sala, inicio);
    CREATE INDEX IF NOT EXISTS idx_reservas_usuario ON reservas (id_usuario, inicio);
    -- para buscar salas libres en una franja sin recorrer toda la tabla (RNF06)
    CREATE INDEX IF NOT EXISTS idx_reservas_franja  ON reservas (estado, inicio);
    """

    def __init__(self, directorio=None):
        super().__init__("reservas.db", directorio)

    @staticmethod
    def _a_reserva(f) -> Reserva:
        return Reserva(
            id=f["id"],
            id_sala=f["id_sala"],
            id_usuario=f["id_usuario"],
            inicio=desde_texto(f["inicio"]),
            fin=desde_texto(f["fin"]),
            motivo=f["motivo"],
            num_asistentes=f["num_asistentes"],
            estado=f["estado"],
            email_usuario=f["email_usuario"],
            nombre_usuario=f["nombre_usuario"],
            nombre_sala=f["nombre_sala"],
        )

    def crear(self, r: Reserva) -> Reserva:
        marca = a_texto(ahora())
        with self.conexion() as con:
            cursor = con.execute(
                """INSERT INTO reservas (id_sala, nombre_sala, id_usuario, email_usuario, nombre_usuario,
                                         inicio, fin, motivo, num_asistentes, estado, creada_en, actualizada_en)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (r.id_sala, r.nombre_sala, r.id_usuario, r.email_usuario, r.nombre_usuario,
                 a_texto(r.inicio), a_texto(r.fin), r.motivo, r.num_asistentes, r.estado.value, marca, marca),
            )
            r.id = cursor.lastrowid
        return r

    def actualizar(self, r: Reserva) -> None:
        with self.conexion() as con:
            con.execute(
                """UPDATE reservas SET inicio = ?, fin = ?, motivo = ?, num_asistentes = ?, estado = ?,
                                       actualizada_en = ? WHERE id = ?""",
                (a_texto(r.inicio), a_texto(r.fin), r.motivo, r.num_asistentes, r.estado.value,
                 a_texto(ahora()), r.id),
            )

    def obtener(self, id_reserva: int) -> Reserva | None:
        with self.conexion() as con:
            f = con.execute("SELECT * FROM reservas WHERE id = ?", (id_reserva,)).fetchone()
        return self._a_reserva(f) if f else None

    def listar(self, id_usuario: int | None = None, id_sala: int | None = None,
               desde: datetime | None = None, hasta: datetime | None = None,
               estado: EstadoReserva | None = None) -> list[Reserva]:
        condiciones, parametros = [], []
        if id_usuario is not None:
            condiciones.append("id_usuario = ?")
            parametros.append(id_usuario)
        if id_sala is not None:
            condiciones.append("id_sala = ?")
            parametros.append(id_sala)
        if desde is not None:
            condiciones.append("fin > ?")
            parametros.append(a_texto(desde))
        if hasta is not None:
            condiciones.append("inicio < ?")
            parametros.append(a_texto(hasta))
        if estado is not None:
            condiciones.append("estado = ?")
            parametros.append(estado.value)
        consulta = "SELECT * FROM reservas"
        if condiciones:
            consulta += " WHERE " + " AND ".join(condiciones)
        with self.conexion() as con:
            filas = con.execute(consulta + " ORDER BY inicio", parametros).fetchall()
        return [self._a_reserva(f) for f in filas]

    def activas_de_sala(self, id_sala: int) -> list[Reserva]:
        with self.conexion() as con:
            filas = con.execute(
                "SELECT * FROM reservas WHERE id_sala = ? AND estado IN (?, ?) ORDER BY inicio",
                (id_sala, *_ACTIVAS),
            ).fetchall()
        return [self._a_reserva(f) for f in filas]

    def activas_de_usuario(self, id_usuario: int) -> list[Reserva]:
        with self.conexion() as con:
            filas = con.execute(
                "SELECT * FROM reservas WHERE id_usuario = ? AND estado IN (?, ?) ORDER BY inicio",
                (id_usuario, *_ACTIVAS),
            ).fetchall()
        return [self._a_reserva(f) for f in filas]

    def salas_ocupadas(self, inicio: datetime, fin: datetime) -> list[int]:
        """Ids de sala con alguna reserva activa que se solapa con [inicio, fin)."""
        with self.conexion() as con:
            filas = con.execute(
                """SELECT DISTINCT id_sala FROM reservas
                   WHERE estado IN (?, ?) AND inicio < ? AND fin > ?""",
                (*_ACTIVAS, a_texto(fin), a_texto(inicio)),
            ).fetchall()
        return [f["id_sala"] for f in filas]

    def finalizar_vencidas(self, momento: datetime) -> int:
        """Pasa a FINALIZADA las reservas confirmadas cuya hora de fin ya ha pasado."""
        with self.conexion() as con:
            cursor = con.execute(
                "UPDATE reservas SET estado = ?, actualizada_en = ? WHERE estado = ? AND fin <= ?",
                (EstadoReserva.FINALIZADA.value, a_texto(momento), EstadoReserva.CONFIRMADA.value,
                 a_texto(momento)),
            )
            return cursor.rowcount
