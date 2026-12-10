"""Jerarquía de usuarios: Usuario (abstracta) -> Empleado / Administrador.

Relaciones del diagrama de clases que se implementan aquí:
    - Herencia: Empleado y Administrador heredan de Usuario.
    - Método abstracto: obtener_rol().
    - Asociación 1 -> 0..* : un Empleado realiza Reservas.
    - Dependencia: Usuario.iniciar_sesion() usa el ServicioAutenticacion para crear el Token.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from datetime import datetime
from typing import TYPE_CHECKING

import bcrypt

from reservasala.dominio.enums import EstadoReserva, Rol
from reservasala.dominio.excepciones import (
    CapacidadExcedidaError,
    CredencialesInvalidasError,
    DatosInvalidosError,
    OperacionNoPermitidaError,
    RecursoNoEncontradoError,
    SalaNoDisponibleError,
    UsuarioInactivoError,
)
from reservasala.dominio.reserva import Reserva
from reservasala.dominio.token import Token

if TYPE_CHECKING:  # solo para las anotaciones de tipo (evita imports circulares)
    from reservasala.dominio.edificio import Edificio
    from reservasala.dominio.sala import Sala
    from reservasala.dominio.servicio_autenticacion import ServicioAutenticacion

_PATRON_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Usuario(ABC):
    """Clase abstracta base de todos los usuarios del sistema."""

    def __init__(
        self,
        id: int | None,
        nombre: str,
        email: str,
        password_hash: str | None = None,
        activo: bool = True,
    ):
        nombre = (nombre or "").strip()
        email = (email or "").strip().lower()
        if not nombre:
            raise DatosInvalidosError("El nombre es obligatorio")
        if not _PATRON_EMAIL.match(email):
            raise DatosInvalidosError("El email no tiene un formato válido")
        self.__id = id
        self.__nombre = nombre
        self.__email = email
        self.__password_hash = password_hash
        self.__activo = bool(activo)

    # ------------------------------------------------------------------ #
    # Propiedades (atributos privados, acceso controlado)
    # ------------------------------------------------------------------ #
    @property
    def id(self) -> int | None:
        return self.__id

    @id.setter
    def id(self, valor: int) -> None:
        if self.__id is not None:
            raise DatosInvalidosError("El id de un usuario no se puede cambiar")
        self.__id = valor

    @property
    def nombre(self) -> str:
        return self.__nombre

    @property
    def email(self) -> str:
        return self.__email

    @property
    def password_hash(self) -> str | None:
        return self.__password_hash

    @property
    def activo(self) -> bool:
        return self.__activo

    # ------------------------------------------------------------------ #
    # Contraseñas (RNF02: bcrypt, nunca en texto plano)
    # ------------------------------------------------------------------ #
    @staticmethod
    def validar_password(password: str) -> None:
        """Política mínima: 8 caracteres, al menos una letra y un número."""
        if (
            not password
            or len(password) < 8
            or not re.search(r"[A-Za-z]", password)
            or not re.search(r"\d", password)
        ):
            raise DatosInvalidosError(
                "La contraseña debe tener al menos 8 caracteres, con letras y números"
            )
        if len(password.encode("utf-8")) > 72:
            raise DatosInvalidosError("La contraseña no puede superar los 72 bytes")

    @staticmethod
    def hashear_password(password: str) -> str:
        Usuario.validar_password(password)
        return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    def establecer_password(self, password: str) -> None:
        self.__password_hash = Usuario.hashear_password(password)

    def comprobar_password(self, password: str) -> bool:
        if not self.__password_hash or not password:
            return False
        try:
            return bcrypt.checkpw(password.encode("utf-8"), self.__password_hash.encode("utf-8"))
        except ValueError:
            return False

    # ------------------------------------------------------------------ #
    # Métodos públicos del diagrama
    # ------------------------------------------------------------------ #
    def iniciar_sesion(self, password: str, servicio_auth: ServicioAutenticacion) -> Token:
        """Comprueba la contraseña y pide al ServicioAutenticacion un Token JWT."""
        if not self.comprobar_password(password):
            raise CredencialesInvalidasError("Email o contraseña incorrectos")
        if not self.__activo:
            raise UsuarioInactivoError("La cuenta está desactivada. Contacta con el administrador")
        return servicio_auth.generar_token(self)

    def cambiar_password(self, actual: str, nueva: str) -> bool:
        """Cambia la contraseña si la actual es correcta. Devuelve True si se cambió."""
        if not self.comprobar_password(actual):
            return False
        if actual == nueva:
            raise DatosInvalidosError("La nueva contraseña debe ser distinta de la actual")
        self.establecer_password(nueva)
        return True

    def activar(self) -> None:
        self.__activo = True

    def desactivar(self) -> None:
        self.__activo = False

    @abstractmethod
    def obtener_rol(self) -> Rol:
        """Cada subclase indica su rol (método abstracto)."""

    def es_administrador(self) -> bool:
        return self.obtener_rol() == Rol.ADMINISTRADOR

    def to_dict(self) -> dict:
        """Representación pública (nunca incluye el hash de la contraseña)."""
        return {
            "id": self.__id,
            "nombre": self.__nombre,
            "email": self.__email,
            "rol": self.obtener_rol().value,
            "activo": self.__activo,
        }

    def __eq__(self, otro: object) -> bool:
        return isinstance(otro, Usuario) and self.__email == otro.email

    def __hash__(self) -> int:
        return hash(self.__email)

    def __repr__(self) -> str:
        return f"{type(self).__name__}(id={self.__id}, email={self.__email!r})"


class Empleado(Usuario):
    """Empleado de la empresa: busca salas y gestiona sus propias reservas."""

    def __init__(
        self,
        id: int | None,
        nombre: str,
        email: str,
        password_hash: str | None = None,
        activo: bool = True,
        departamento: str = "",
    ):
        super().__init__(id, nombre, email, password_hash, activo)
        self.__departamento = (departamento or "").strip()
        self.__reservas: list[Reserva] = []

    @property
    def departamento(self) -> str:
        return self.__departamento

    def obtener_rol(self) -> Rol:
        return Rol.EMPLEADO

    def crear_reserva(
        self,
        sala: Sala,
        inicio: datetime,
        fin: datetime,
        motivo: str = "",
        num_asistentes: int = 1,
        ahora: datetime | None = None,
    ) -> Reserva:
        """Crea una reserva PENDIENTE sobre la sala si se cumplen las reglas de negocio (RF04, RF05)."""
        if not self.activo:
            raise UsuarioInactivoError("La cuenta está desactivada")
        if ahora is not None and inicio < ahora:
            raise DatosInvalidosError("No se puede reservar en una fecha u hora pasada")
        if num_asistentes < 1:
            raise DatosInvalidosError("Debe haber al menos un asistente")
        if num_asistentes > sala.capacidad:
            raise CapacidadExcedidaError(
                f"La sala '{sala.nombre}' admite como máximo {sala.capacidad} personas "
                f"y se han indicado {num_asistentes}"
            )
        if not sala.habilitada:
            raise SalaNoDisponibleError(f"La sala '{sala.nombre}' está deshabilitada")

        reserva = Reserva(
            id=None,
            id_sala=sala.id,
            id_usuario=self.id,
            inicio=inicio,
            fin=fin,
            motivo=motivo,
            num_asistentes=num_asistentes,
            estado=EstadoReserva.PENDIENTE,
            email_usuario=self.email,
            nombre_usuario=self.nombre,
            nombre_sala=sala.nombre,
        )
        if not sala.esta_disponible(inicio, fin):
            raise SalaNoDisponibleError(
                f"La sala '{sala.nombre}' no está disponible en ese horario"
            )
        # Evita bloquear varias salas «por si acaso»: una persona, una reunión a la vez
        otra = self.reserva_solapada(inicio, fin)
        if otra is not None:
            raise OperacionNoPermitidaError(
                f"Ya tienes otra reserva en ese horario: {otra.nombre_sala or 'otra sala'}, "
                f"de {otra.inicio:%H:%M} a {otra.fin:%H:%M}"
            )
        sala.registrar_reserva(reserva)
        self.__reservas.append(reserva)
        return reserva

    def reserva_solapada(self, inicio: datetime, fin: datetime, excluir_reserva: int | None = None) -> Reserva | None:
        """Reserva activa propia que coincide en el tiempo con [inicio, fin), si la hay."""
        for r in self.__reservas:
            if excluir_reserva is not None and r.id == excluir_reserva:
                continue
            if r.esta_activa() and r.solapa_con(inicio, fin):
                return r
        return None

    def agregar_reserva(self, reserva: Reserva) -> None:
        """Asocia al empleado una reserva ya existente (p. ej. cargada de la base de datos)."""
        if reserva.id_usuario != self.id:
            raise DatosInvalidosError("La reserva no pertenece a este empleado")
        self.__reservas.append(reserva)

    def cancelar_reserva(self, id_reserva: int, ahora: datetime | None = None) -> bool:
        """Cancela una reserva propia que aún no ha comenzado (RF08).

        Devuelve False si la reserva no pertenece al empleado.
        """
        reserva = next((r for r in self.__reservas if r.id == id_reserva), None)
        if reserva is None:
            return False
        if ahora is not None and reserva.ha_comenzado(ahora):
            raise OperacionNoPermitidaError("No se puede cancelar una reserva que ya ha comenzado")
        reserva.cancelar()
        return True

    def consultar_reservas(self) -> list[Reserva]:
        """Listado de reservas del empleado ordenado por fecha (RF06)."""
        return sorted(self.__reservas, key=lambda r: r.inicio)

    def to_dict(self) -> dict:
        datos = super().to_dict()
        datos["departamento"] = self.__departamento
        return datos


class Administrador(Usuario):
    """Administrador: gestiona edificios, salas y usuarios y consulta estadísticas."""

    def __init__(
        self,
        id: int | None,
        nombre: str,
        email: str,
        password_hash: str | None = None,
        activo: bool = True,
        nivel_acceso: int = 1,
    ):
        super().__init__(id, nombre, email, password_hash, activo)
        if nivel_acceso < 1:
            raise DatosInvalidosError("El nivel de acceso debe ser 1 o superior")
        self.__nivel_acceso = nivel_acceso

    @property
    def nivel_acceso(self) -> int:
        return self.__nivel_acceso

    def obtener_rol(self) -> Rol:
        return Rol.ADMINISTRADOR

    # --- Gestión de salas (RF10). El Edificio es el agregado que contiene las salas ---
    def crear_sala(self, edificio: Edificio, datos: dict) -> Sala:
        from reservasala.dominio.sala import Sala

        sala = Sala(
            id=datos.get("id"),
            nombre=datos.get("nombre", ""),
            capacidad=datos.get("capacidad", 0),
            planta=datos.get("planta", 0),
            habilitada=datos.get("habilitada", True),
        )
        edificio.agregar_sala(sala)
        return sala

    def modificar_sala(self, edificio: Edificio, id_sala: int, datos: dict) -> Sala:
        sala = edificio.buscar_sala(id_sala)
        if sala is None:
            raise RecursoNoEncontradoError(f"No existe la sala {id_sala} en el edificio")
        sala.actualizar(**datos)
        return sala

    def eliminar_sala(self, edificio: Edificio, id_sala: int, ahora: datetime | None = None) -> bool:
        """Elimina la sala del edificio y cancela sus reservas futuras."""
        sala = edificio.buscar_sala(id_sala)
        if sala is None:
            return False
        for reserva in sala.reservas:
            if reserva.esta_activa() and (ahora is None or not reserva.ha_comenzado(ahora)):
                reserva.cancelar()
        return edificio.eliminar_sala(id_sala)

    # --- Gestión de usuarios (RF11) ---
    def gestionar_usuario(self, usuario: Usuario, activo: bool) -> None:
        if usuario.id == self.id and not activo:
            raise DatosInvalidosError("Un administrador no puede desactivar su propia cuenta")
        if activo:
            usuario.activar()
        else:
            usuario.desactivar()

    # --- Estadísticas de ocupación (RF12) ---
    def ver_estadisticas(
        self,
        salas: list[Sala],
        desde: datetime | None = None,
        hasta: datetime | None = None,
        hora_apertura: int = 8,
        hora_cierre: int = 20,
    ) -> dict:
        """Ocupación por sala y por franja horaria a partir de las reservas de cada sala."""
        validas = (EstadoReserva.CONFIRMADA, EstadoReserva.FINALIZADA)

        def en_rango(r: Reserva) -> bool:
            return (desde is None or r.fin > desde) and (hasta is None or r.inicio < hasta)

        dias = 1
        if desde and hasta and hasta > desde:
            dias = max(1, round((hasta - desde).total_seconds() / 86400))
        horas_disponibles_sala = dias * (hora_cierre - hora_apertura)

        por_sala = []
        por_franja = {f"{h:02d}:00": 0 for h in range(hora_apertura, hora_cierre)}
        total_reservas = 0
        total_canceladas = 0
        total_horas = 0.0

        for sala in salas:
            reservas = [r for r in sala.reservas if en_rango(r)]
            activas = [r for r in reservas if r.estado in validas]
            canceladas = [r for r in reservas if r.estado == EstadoReserva.CANCELADA]
            horas = round(sum(r.duracion_horas() for r in activas), 2)
            total_reservas += len(activas)
            total_canceladas += len(canceladas)
            total_horas += horas
            por_sala.append(
                {
                    "id_sala": sala.id,
                    "nombre": sala.nombre,
                    "capacidad": sala.capacidad,
                    "reservas": len(activas),
                    "canceladas": len(canceladas),
                    "horas_reservadas": horas,
                    "ocupacion_pct": round(100 * horas / horas_disponibles_sala, 1)
                    if horas_disponibles_sala
                    else 0.0,
                    "media_asistentes": round(
                        sum(r.num_asistentes for r in activas) / len(activas), 1
                    )
                    if activas
                    else 0.0,
                }
            )
            for r in activas:
                for hora in range(hora_apertura, hora_cierre):
                    franja_ini = r.inicio.replace(hour=hora, minute=0)
                    franja_fin = r.inicio.replace(hour=hora, minute=59)
                    if r.inicio <= franja_fin and r.fin > franja_ini:
                        por_franja[f"{hora:02d}:00"] += 1

        por_sala.sort(key=lambda s: s["horas_reservadas"], reverse=True)
        sala_mas_usada = por_sala[0]["nombre"] if por_sala and por_sala[0]["reservas"] else None
        franja_pico = max(por_franja, key=por_franja.get) if any(por_franja.values()) else None
        return {
            "desde": desde.isoformat() if desde else None,
            "hasta": hasta.isoformat() if hasta else None,
            "total_salas": len(salas),
            "total_reservas": total_reservas,
            "total_canceladas": total_canceladas,
            "horas_reservadas": round(total_horas, 2),
            "sala_mas_usada": sala_mas_usada,
            "franja_mas_demandada": franja_pico,
            "por_sala": por_sala,
            "por_franja": por_franja,
        }

    def to_dict(self) -> dict:
        datos = super().to_dict()
        datos["nivel_acceso"] = self.__nivel_acceso
        return datos


def crear_usuario_por_rol(rol: Rol | str, **datos) -> Usuario:
    """Fábrica sencilla: devuelve un Empleado o un Administrador según el rol."""
    rol = Rol(rol)
    if rol == Rol.ADMINISTRADOR:
        datos.pop("departamento", None)
        return Administrador(**datos)
    datos.pop("nivel_acceso", None)
    return Empleado(**datos)
