"""Clase Sala.

- Composición: pertenece a un Edificio (si se elimina el edificio, se eliminan sus salas).
- Agregación: dispone de 0..* Equipamiento.
- Asociación: tiene 0..* Reservas; cada reserva es sobre exactamente 1 sala.
"""

from __future__ import annotations

from datetime import datetime

from reservasala.dominio.equipamiento import Equipamiento
from reservasala.dominio.excepciones import DatosInvalidosError
from reservasala.dominio.reserva import Reserva


class Sala:
    def __init__(
        self,
        id: int | None,
        nombre: str,
        capacidad: int,
        planta: int = 0,
        habilitada: bool = True,
        id_edificio: int | None = None,
        nombre_edificio: str = "",
    ):
        self.__id = id
        self.__nombre = ""
        self.__capacidad = 0
        self.__planta = 0
        self.__habilitada = bool(habilitada)
        self.__id_edificio = id_edificio
        self.__nombre_edificio = nombre_edificio
        self.__equipamiento: list[Equipamiento] = []
        self.__reservas: list[Reserva] = []
        # Se usan los métodos de validación también en la construcción
        self.actualizar(nombre=nombre, capacidad=capacidad, planta=planta)

    # --- Propiedades -------------------------------------------------- #
    @property
    def id(self) -> int | None:
        return self.__id

    @id.setter
    def id(self, valor: int) -> None:
        if self.__id is not None:
            raise DatosInvalidosError("El id de una sala no se puede cambiar")
        self.__id = valor

    @property
    def nombre(self) -> str:
        return self.__nombre

    @property
    def capacidad(self) -> int:
        return self.__capacidad

    @property
    def planta(self) -> int:
        return self.__planta

    @property
    def habilitada(self) -> bool:
        return self.__habilitada

    @property
    def id_edificio(self) -> int | None:
        return self.__id_edificio

    @property
    def nombre_edificio(self) -> str:
        return self.__nombre_edificio

    @property
    def equipamiento(self) -> list[Equipamiento]:
        return list(self.__equipamiento)

    @property
    def reservas(self) -> list[Reserva]:
        return list(self.__reservas)

    # --- Métodos del diagrama ------------------------------------------ #
    def esta_disponible(self, inicio: datetime, fin: datetime, excluir_reserva: int | None = None) -> bool:
        """True si la sala está habilitada y ninguna reserva activa se solapa con [inicio, fin)."""
        if not self.__habilitada:
            return False
        for reserva in self.__reservas:
            if excluir_reserva is not None and reserva.id == excluir_reserva:
                continue
            if reserva.esta_activa() and reserva.solapa_con(inicio, fin):
                return False
        return True

    def agregar_equipamiento(self, e: Equipamiento) -> None:
        if e not in self.__equipamiento:
            self.__equipamiento.append(e)

    # --- Métodos auxiliares --------------------------------------------- #
    def quitar_equipamiento(self, id_equipamiento: int) -> bool:
        antes = len(self.__equipamiento)
        self.__equipamiento = [e for e in self.__equipamiento if e.id != id_equipamiento]
        return len(self.__equipamiento) < antes

    def tiene_equipamiento(self, nombres: list[str]) -> bool:
        """True si la sala dispone de todo el equipamiento pedido (sin distinguir mayúsculas)."""
        disponibles = {e.nombre.lower() for e in self.__equipamiento}
        return all(n.strip().lower() in disponibles for n in nombres if n.strip())

    def registrar_reserva(self, reserva: Reserva) -> None:
        if reserva.id_sala is not None and self.__id is not None and reserva.id_sala != self.__id:
            raise DatosInvalidosError("La reserva no corresponde a esta sala")
        self.__reservas.append(reserva)

    def asignar_edificio(self, id_edificio: int | None, nombre_edificio: str = "") -> None:
        self.__id_edificio = id_edificio
        self.__nombre_edificio = nombre_edificio

    def habilitar(self) -> None:
        self.__habilitada = True

    def deshabilitar(self) -> None:
        self.__habilitada = False

    def actualizar(self, nombre: str | None = None, capacidad: int | None = None, planta: int | None = None,
                   habilitada: bool | None = None) -> None:
        if nombre is not None:
            nombre = nombre.strip()
            if not nombre:
                raise DatosInvalidosError("El nombre de la sala es obligatorio")
            self.__nombre = nombre
        if capacidad is not None:
            if int(capacidad) < 1:
                raise DatosInvalidosError("La capacidad de la sala debe ser al menos 1")
            if int(capacidad) > 500:
                raise DatosInvalidosError("La capacidad máxima permitida es 500 personas")
            self.__capacidad = int(capacidad)
        if planta is not None:
            self.__planta = int(planta)
        if habilitada is not None:
            self.__habilitada = bool(habilitada)

    def to_dict(self) -> dict:
        return {
            "id": self.__id,
            "nombre": self.__nombre,
            "capacidad": self.__capacidad,
            "planta": self.__planta,
            "habilitada": self.__habilitada,
            "id_edificio": self.__id_edificio,
            "nombre_edificio": self.__nombre_edificio,
            "equipamiento": [e.to_dict() for e in self.__equipamiento],
        }

    def __repr__(self) -> str:
        return f"Sala(id={self.__id}, {self.__nombre!r}, capacidad={self.__capacidad})"
