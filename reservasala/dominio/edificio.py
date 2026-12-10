"""Clase Edificio.

Relación de COMPOSICIÓN con Sala: un edificio contiene 0..* salas (se da de alta
antes que sus salas) y, si se elimina el edificio, desaparecen también sus salas.
"""

from __future__ import annotations

from reservasala.dominio.excepciones import DatosInvalidosError
from reservasala.dominio.sala import Sala


class Edificio:
    def __init__(self, id: int | None, nombre: str, direccion: str = ""):
        nombre = (nombre or "").strip()
        if not nombre:
            raise DatosInvalidosError("El nombre del edificio es obligatorio")
        self.__id = id
        self.__nombre = nombre
        self.__direccion = (direccion or "").strip()
        self.__salas: list[Sala] = []

    @property
    def id(self) -> int | None:
        return self.__id

    @id.setter
    def id(self, valor: int) -> None:
        if self.__id is not None:
            raise DatosInvalidosError("El id de un edificio no se puede cambiar")
        self.__id = valor
        for sala in self.__salas:
            sala.asignar_edificio(valor, self.__nombre)

    @property
    def nombre(self) -> str:
        return self.__nombre

    @property
    def direccion(self) -> str:
        return self.__direccion

    def actualizar(self, nombre: str | None = None, direccion: str | None = None) -> None:
        if nombre is not None:
            if not nombre.strip():
                raise DatosInvalidosError("El nombre del edificio es obligatorio")
            self.__nombre = nombre.strip()
        if direccion is not None:
            self.__direccion = direccion.strip()

    # --- Métodos del diagrama ------------------------------------------ #
    def agregar_sala(self, sala: Sala) -> None:
        if any(s.nombre.lower() == sala.nombre.lower() for s in self.__salas):
            raise DatosInvalidosError(
                f"Ya existe una sala llamada '{sala.nombre}' en el edificio '{self.__nombre}'"
            )
        sala.asignar_edificio(self.__id, self.__nombre)
        self.__salas.append(sala)

    def listar_salas(self) -> list[Sala]:
        return list(self.__salas)

    # --- Métodos auxiliares --------------------------------------------- #
    def buscar_sala(self, id_sala: int) -> Sala | None:
        return next((s for s in self.__salas if s.id == id_sala), None)

    def eliminar_sala(self, id_sala: int) -> bool:
        sala = self.buscar_sala(id_sala)
        if sala is None:
            return False
        self.__salas.remove(sala)
        return True

    def capacidad_total(self) -> int:
        return sum(s.capacidad for s in self.__salas)

    def to_dict(self, incluir_salas: bool = True) -> dict:
        datos = {"id": self.__id, "nombre": self.__nombre, "direccion": self.__direccion}
        if incluir_salas:
            datos["salas"] = [s.to_dict() for s in self.__salas]
        return datos

    def __repr__(self) -> str:
        return f"Edificio(id={self.__id}, {self.__nombre!r}, salas={len(self.__salas)})"
