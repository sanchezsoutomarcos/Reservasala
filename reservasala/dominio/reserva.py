"""Clase Reserva.

Una Reserva se hace sobre exactamente 1 Sala y la realiza 1 Empleado.
En una arquitectura de microservicios cada servicio es dueño de sus datos,
así que la reserva guarda la sala y el usuario por su identificador
(id_sala, id_usuario) además de su nombre/email para poder mostrarlos y notificar.
"""

from __future__ import annotations

from datetime import datetime

from reservasala.dominio.enums import EstadoReserva
from reservasala.dominio.excepciones import DatosInvalidosError, OperacionNoPermitidaError


class Reserva:
    def __init__(
        self,
        id: int | None,
        id_sala: int | None,
        id_usuario: int | None,
        inicio: datetime,
        fin: datetime,
        motivo: str = "",
        num_asistentes: int = 1,
        estado: EstadoReserva | str = EstadoReserva.PENDIENTE,
        email_usuario: str = "",
        nombre_usuario: str = "",
        nombre_sala: str = "",
    ):
        Reserva._validar_horario(inicio, fin)
        if num_asistentes < 1:
            raise DatosInvalidosError("Debe haber al menos un asistente")
        self.__id = id
        self.__id_sala = id_sala
        self.__id_usuario = id_usuario
        self.__inicio = inicio
        self.__fin = fin
        self.__motivo = (motivo or "").strip()
        self.__num_asistentes = int(num_asistentes)
        self.__estado = EstadoReserva(estado)
        self.__email_usuario = email_usuario
        self.__nombre_usuario = nombre_usuario
        self.__nombre_sala = nombre_sala

    # ------------------------------------------------------------------ #
    @staticmethod
    def _validar_horario(inicio: datetime, fin: datetime) -> None:
        if not isinstance(inicio, datetime) or not isinstance(fin, datetime):
            raise DatosInvalidosError("Las fechas de inicio y fin son obligatorias")
        if fin <= inicio:
            raise DatosInvalidosError("La hora de fin debe ser posterior a la de inicio")

    # --- Propiedades -------------------------------------------------- #
    @property
    def id(self) -> int | None:
        return self.__id

    @id.setter
    def id(self, valor: int) -> None:
        if self.__id is not None:
            raise DatosInvalidosError("El id de una reserva no se puede cambiar")
        self.__id = valor

    @property
    def id_sala(self) -> int | None:
        return self.__id_sala

    @property
    def id_usuario(self) -> int | None:
        return self.__id_usuario

    @property
    def inicio(self) -> datetime:
        return self.__inicio

    @property
    def fin(self) -> datetime:
        return self.__fin

    @property
    def motivo(self) -> str:
        return self.__motivo

    @property
    def num_asistentes(self) -> int:
        return self.__num_asistentes

    @property
    def estado(self) -> EstadoReserva:
        return self.__estado

    @property
    def email_usuario(self) -> str:
        return self.__email_usuario

    @property
    def nombre_usuario(self) -> str:
        return self.__nombre_usuario

    @property
    def nombre_sala(self) -> str:
        return self.__nombre_sala

    # --- Métodos del diagrama ------------------------------------------ #
    def confirmar(self) -> None:
        if self.__estado != EstadoReserva.PENDIENTE:
            raise OperacionNoPermitidaError(
                f"Solo se puede confirmar una reserva PENDIENTE (estado actual: {self.__estado.value})"
            )
        self.__estado = EstadoReserva.CONFIRMADA

    def cancelar(self) -> None:
        if not self.esta_activa():
            raise OperacionNoPermitidaError(
                f"La reserva no se puede cancelar porque está {self.__estado.value}"
            )
        self.__estado = EstadoReserva.CANCELADA

    def modificar(self, inicio: datetime, fin: datetime) -> None:
        """Cambia el horario de la reserva (RF07). La disponibilidad la comprueba la Sala."""
        if not self.esta_activa():
            raise OperacionNoPermitidaError(
                f"La reserva no se puede modificar porque está {self.__estado.value}"
            )
        Reserva._validar_horario(inicio, fin)
        self.__inicio = inicio
        self.__fin = fin

    def solapa_con(self, inicio: datetime, fin: datetime) -> bool:
        """Dos intervalos [a, b) y [c, d) se solapan si a < d y c < b."""
        return self.__inicio < fin and inicio < self.__fin

    # --- Métodos auxiliares --------------------------------------------- #
    def esta_activa(self) -> bool:
        return self.__estado in (EstadoReserva.PENDIENTE, EstadoReserva.CONFIRMADA)

    def ha_comenzado(self, ahora: datetime) -> bool:
        return ahora >= self.__inicio

    def finalizar_si_procede(self, ahora: datetime) -> bool:
        """Marca como FINALIZADA una reserva confirmada cuya hora de fin ya pasó."""
        if self.__estado == EstadoReserva.CONFIRMADA and ahora >= self.__fin:
            self.__estado = EstadoReserva.FINALIZADA
            return True
        return False

    def duracion_horas(self) -> float:
        return (self.__fin - self.__inicio).total_seconds() / 3600

    def to_dict(self) -> dict:
        return {
            "id": self.__id,
            "id_sala": self.__id_sala,
            "nombre_sala": self.__nombre_sala,
            "id_usuario": self.__id_usuario,
            "email_usuario": self.__email_usuario,
            "nombre_usuario": self.__nombre_usuario,
            "inicio": self.__inicio.isoformat(),
            "fin": self.__fin.isoformat(),
            "motivo": self.__motivo,
            "num_asistentes": self.__num_asistentes,
            "estado": self.__estado.value,
        }

    def __repr__(self) -> str:
        return (
            f"Reserva(id={self.__id}, sala={self.__id_sala}, "
            f"{self.__inicio:%d/%m %H:%M}-{self.__fin:%H:%M}, {self.__estado.value})"
        )
