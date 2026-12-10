"""Clase Equipamiento.

Relación de AGREGACIÓN con Sala: el equipamiento existe de forma
independiente (tiene su propio ciclo de vida) y se comparte entre salas: el mismo
tipo de equipo (p. ej. «Proyector») puede estar en varias salas a la vez y
sigue existiendo aunque se borre una sala.
"""

from reservasala.dominio.excepciones import DatosInvalidosError


class Equipamiento:
    def __init__(self, id: int | None, nombre: str, tipo: str = "general"):
        nombre = (nombre or "").strip()
        if not nombre:
            raise DatosInvalidosError("El nombre del equipamiento es obligatorio")
        self.__id = id
        self.__nombre = nombre
        self.__tipo = (tipo or "general").strip()

    @property
    def id(self) -> int | None:
        return self.__id

    @property
    def nombre(self) -> str:
        return self.__nombre

    @property
    def tipo(self) -> str:
        return self.__tipo

    def to_dict(self) -> dict:
        return {"id": self.__id, "nombre": self.__nombre, "tipo": self.__tipo}

    def __eq__(self, otro: object) -> bool:
        if not isinstance(otro, Equipamiento):
            return False
        if self.__id is not None and otro.id is not None:
            return self.__id == otro.id
        return self.__nombre.lower() == otro.nombre.lower()

    def __hash__(self) -> int:
        return hash(self.__nombre.lower())

    def __repr__(self) -> str:
        return f"Equipamiento({self.__nombre!r})"
