"""Persistencia: clase base para los repositorios SQLite.

Cada microservicio tiene SU PROPIA base de datos (patrón "database per
service"): ningún servicio accede a las tablas de otro, solo a su API.
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from reservasala.config import config


class BaseDatosSQLite:
    """Repositorio base: abre una conexión por operación (seguro con varios hilos)."""

    ESQUEMA: str = ""  # cada repositorio define sus tablas

    def __init__(self, nombre_fichero: str, directorio: Path | None = None):
        directorio = Path(directorio or config.DATA_DIR)
        directorio.mkdir(parents=True, exist_ok=True)
        self._ruta = directorio / nombre_fichero
        self._inicializar()

    @property
    def ruta(self) -> Path:
        return self._ruta

    @contextmanager
    def conexion(self) -> Iterator[sqlite3.Connection]:
        con = sqlite3.connect(self._ruta, timeout=10)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def _inicializar(self) -> None:
        with self.conexion() as con:
            con.execute("PRAGMA journal_mode = WAL")
            con.executescript(self.ESQUEMA)
