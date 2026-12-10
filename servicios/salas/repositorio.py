"""Repositorio del servicio de Salas: edificios, salas y equipamiento (BD propia)."""

from reservasala.bd import BaseDatosSQLite
from reservasala.dominio import DatosInvalidosError, Edificio, Equipamiento, Sala


class RepositorioSalas(BaseDatosSQLite):
    ESQUEMA = """
    CREATE TABLE IF NOT EXISTS edificios (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre    TEXT NOT NULL UNIQUE,
        direccion TEXT NOT NULL DEFAULT ''
    );
    -- Composición: al borrar un edificio se borran sus salas (ON DELETE CASCADE)
    CREATE TABLE IF NOT EXISTS salas (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        id_edificio INTEGER NOT NULL REFERENCES edificios(id) ON DELETE CASCADE,
        nombre      TEXT    NOT NULL,
        capacidad   INTEGER NOT NULL CHECK (capacidad > 0),
        planta      INTEGER NOT NULL DEFAULT 0,
        habilitada  INTEGER NOT NULL DEFAULT 1,
        UNIQUE (id_edificio, nombre)
    );
    -- Agregación: el equipamiento existe por sí mismo y se asigna a salas (N:M)
    CREATE TABLE IF NOT EXISTS equipamiento (
        id     INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre TEXT NOT NULL UNIQUE COLLATE NOCASE,
        tipo   TEXT NOT NULL DEFAULT 'general'
    );
    CREATE TABLE IF NOT EXISTS sala_equipamiento (
        id_sala         INTEGER NOT NULL REFERENCES salas(id) ON DELETE CASCADE,
        id_equipamiento INTEGER NOT NULL REFERENCES equipamiento(id) ON DELETE CASCADE,
        PRIMARY KEY (id_sala, id_equipamiento)
    );
    """

    def __init__(self, directorio=None):
        super().__init__("salas.db", directorio)

    # ------------------------------ Edificios ---------------------------- #
    def crear_edificio(self, edificio: Edificio) -> Edificio:
        with self.conexion() as con:
            if con.execute("SELECT 1 FROM edificios WHERE lower(nombre) = lower(?)", (edificio.nombre,)).fetchone():
                raise DatosInvalidosError(f"Ya existe un edificio llamado '{edificio.nombre}'")
            cursor = con.execute(
                "INSERT INTO edificios (nombre, direccion) VALUES (?, ?)", (edificio.nombre, edificio.direccion)
            )
            edificio.id = cursor.lastrowid
        return edificio

    def obtener_edificio(self, id_edificio: int) -> Edificio | None:
        with self.conexion() as con:
            fila = con.execute("SELECT * FROM edificios WHERE id = ?", (id_edificio,)).fetchone()
        if fila is None:
            return None
        edificio = Edificio(fila["id"], fila["nombre"], fila["direccion"])
        for sala in self.listar_salas(id_edificio=id_edificio, incluir_deshabilitadas=True):
            edificio.agregar_sala(sala)
        return edificio

    def listar_edificios(self) -> list[Edificio]:
        with self.conexion() as con:
            ids = [f["id"] for f in con.execute("SELECT id FROM edificios ORDER BY nombre").fetchall()]
        return [self.obtener_edificio(i) for i in ids]

    def actualizar_edificio(self, edificio: Edificio) -> None:
        with self.conexion() as con:
            con.execute(
                "UPDATE edificios SET nombre = ?, direccion = ? WHERE id = ?",
                (edificio.nombre, edificio.direccion, edificio.id),
            )

    def eliminar_edificio(self, id_edificio: int) -> None:
        with self.conexion() as con:
            con.execute("DELETE FROM edificios WHERE id = ?", (id_edificio,))

    def contar_edificios(self) -> int:
        with self.conexion() as con:
            return con.execute("SELECT COUNT(*) FROM edificios").fetchone()[0]

    # -------------------------------- Salas ------------------------------ #
    def _cargar_equipamiento(self, con, sala: Sala) -> None:
        filas = con.execute(
            """SELECT e.* FROM equipamiento e
               JOIN sala_equipamiento se ON se.id_equipamiento = e.id
               WHERE se.id_sala = ? ORDER BY e.nombre""",
            (sala.id,),
        ).fetchall()
        for f in filas:
            sala.agregar_equipamiento(Equipamiento(f["id"], f["nombre"], f["tipo"]))

    def _a_sala(self, con, fila) -> Sala:
        sala = Sala(
            id=fila["id"],
            nombre=fila["nombre"],
            capacidad=fila["capacidad"],
            planta=fila["planta"],
            habilitada=bool(fila["habilitada"]),
            id_edificio=fila["id_edificio"],
            nombre_edificio=fila["nombre_edificio"],
        )
        self._cargar_equipamiento(con, sala)
        return sala

    _SELECT_SALAS = """SELECT s.*, e.nombre AS nombre_edificio
                       FROM salas s JOIN edificios e ON e.id = s.id_edificio"""

    def crear_sala(self, sala: Sala) -> Sala:
        with self.conexion() as con:
            cursor = con.execute(
                "INSERT INTO salas (id_edificio, nombre, capacidad, planta, habilitada) VALUES (?, ?, ?, ?, ?)",
                (sala.id_edificio, sala.nombre, sala.capacidad, sala.planta, int(sala.habilitada)),
            )
            sala.id = cursor.lastrowid
            for e in sala.equipamiento:
                con.execute("INSERT OR IGNORE INTO sala_equipamiento VALUES (?, ?)", (sala.id, e.id))
        return sala

    def obtener_sala(self, id_sala: int) -> Sala | None:
        with self.conexion() as con:
            fila = con.execute(self._SELECT_SALAS + " WHERE s.id = ?", (id_sala,)).fetchone()
            return self._a_sala(con, fila) if fila else None

    def listar_salas(
        self,
        id_edificio: int | None = None,
        capacidad_min: int | None = None,
        incluir_deshabilitadas: bool = False,
    ) -> list[Sala]:
        condiciones, parametros = [], []
        if id_edificio is not None:
            condiciones.append("s.id_edificio = ?")
            parametros.append(id_edificio)
        if capacidad_min:
            condiciones.append("s.capacidad >= ?")
            parametros.append(capacidad_min)
        if not incluir_deshabilitadas:
            condiciones.append("s.habilitada = 1")
        consulta = self._SELECT_SALAS
        if condiciones:
            consulta += " WHERE " + " AND ".join(condiciones)
        consulta += " ORDER BY e.nombre, s.planta, s.nombre"
        with self.conexion() as con:
            return [self._a_sala(con, f) for f in con.execute(consulta, parametros).fetchall()]

    def actualizar_sala(self, sala: Sala) -> None:
        with self.conexion() as con:
            con.execute(
                "UPDATE salas SET nombre = ?, capacidad = ?, planta = ?, habilitada = ? WHERE id = ?",
                (sala.nombre, sala.capacidad, sala.planta, int(sala.habilitada), sala.id),
            )

    def eliminar_sala(self, id_sala: int) -> None:
        with self.conexion() as con:
            con.execute("DELETE FROM salas WHERE id = ?", (id_sala,))

    # ----------------------------- Equipamiento --------------------------- #
    def crear_equipamiento(self, equipo: Equipamiento) -> Equipamiento:
        with self.conexion() as con:
            if con.execute("SELECT 1 FROM equipamiento WHERE nombre = ?", (equipo.nombre,)).fetchone():
                raise DatosInvalidosError(f"Ya existe el equipamiento '{equipo.nombre}'")
            cursor = con.execute(
                "INSERT INTO equipamiento (nombre, tipo) VALUES (?, ?)", (equipo.nombre, equipo.tipo)
            )
        return Equipamiento(cursor.lastrowid, equipo.nombre, equipo.tipo)

    def obtener_equipamiento(self, id_equipamiento: int) -> Equipamiento | None:
        with self.conexion() as con:
            f = con.execute("SELECT * FROM equipamiento WHERE id = ?", (id_equipamiento,)).fetchone()
        return Equipamiento(f["id"], f["nombre"], f["tipo"]) if f else None

    def listar_equipamiento(self) -> list[Equipamiento]:
        with self.conexion() as con:
            filas = con.execute("SELECT * FROM equipamiento ORDER BY nombre").fetchall()
        return [Equipamiento(f["id"], f["nombre"], f["tipo"]) for f in filas]

    def eliminar_equipamiento(self, id_equipamiento: int) -> None:
        with self.conexion() as con:
            con.execute("DELETE FROM equipamiento WHERE id = ?", (id_equipamiento,))

    def asignar_equipamiento(self, id_sala: int, id_equipamiento: int) -> None:
        with self.conexion() as con:
            con.execute("INSERT OR IGNORE INTO sala_equipamiento VALUES (?, ?)", (id_sala, id_equipamiento))

    def quitar_equipamiento(self, id_sala: int, id_equipamiento: int) -> None:
        with self.conexion() as con:
            con.execute(
                "DELETE FROM sala_equipamiento WHERE id_sala = ? AND id_equipamiento = ?", (id_sala, id_equipamiento)
            )
