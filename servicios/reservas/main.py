"""Microservicio de Reservas: crear, modificar, cancelar y consultar reservas."""

from datetime import datetime

from fastapi import Depends, Query, status
from pydantic import BaseModel, Field, field_validator, model_validator

from reservasala.api import crear_app
from reservasala.cliente_http import ClienteServicio
from reservasala.config import config
from reservasala.dominio import Reserva
from reservasala.seguridad import (
    UsuarioAutenticado,
    requiere_admin,
    requiere_clave_interna,
    requiere_empleado,
    usuario_actual,
)
from reservasala.tiempo import a_hora_local
from servicios.reservas.repositorio import RepositorioReservas
from servicios.reservas.service import ClienteSalas, NotificadorHTTP, ServicioReservas

app = crear_app(
    "reservas",
    "ReservaSala · Servicio de Reservas",
    "Creación, modificación, cancelación y consulta de reservas con control de solapamientos.",
)
servicio = ServicioReservas(
    RepositorioReservas(),
    ClienteSalas(ClienteServicio("salas", config.SALAS_URL)),
    NotificadorHTTP(ClienteServicio("notificaciones", config.NOTIFICACIONES_URL)),
)


# ----------------------------- Esquemas ----------------------------------- #
class _Horario(BaseModel):
    inicio: datetime = Field(examples=["2026-12-14T10:00"])
    fin: datetime = Field(examples=["2026-12-14T11:00"])

    @field_validator("inicio", "fin")
    @classmethod
    def _hora_local(cls, v: datetime) -> datetime:
        return a_hora_local(v)

    @model_validator(mode="after")
    def _orden(self):
        if self.fin <= self.inicio:
            raise ValueError("La hora de fin debe ser posterior a la de inicio")
        return self


class ReservaIn(_Horario):
    id_sala: int = Field(examples=[2])
    motivo: str = Field(default="", max_length=200, examples=["Reunión de equipo"])
    num_asistentes: int = Field(default=1, ge=1, le=500, examples=[5])


class ModificarIn(_Horario):
    pass


class ReservaOut(BaseModel):
    id: int
    id_sala: int
    nombre_sala: str
    id_usuario: int
    email_usuario: str
    nombre_usuario: str
    inicio: datetime
    fin: datetime
    motivo: str
    num_asistentes: int
    estado: str


class OcupadasOut(BaseModel):
    salas_ocupadas: list[int]


class CanceladasOut(BaseModel):
    canceladas: int


def _salida(r: Reserva) -> ReservaOut:
    return ReservaOut(**r.to_dict())


def _fecha(valor: datetime | None) -> datetime | None:
    return a_hora_local(valor) if valor else None


# ----------------------------- Endpoints ---------------------------------- #
@app.post("/reservas", response_model=ReservaOut, status_code=status.HTTP_201_CREATED, tags=["reservas"],
          summary="RF04/RF05 · Reservar una sala (409 si está ocupada)")
def crear_reserva(datos: ReservaIn, usuario: UsuarioAutenticado = Depends(requiere_empleado)):
    reserva = servicio.crear(usuario, datos.id_sala, datos.inicio, datos.fin, datos.motivo, datos.num_asistentes)
    return _salida(reserva)


@app.get("/reservas/mias", response_model=list[ReservaOut], tags=["reservas"],
         summary="RF06 · Mis reservas (pasadas y futuras)")
def mis_reservas(usuario: UsuarioAutenticado = Depends(usuario_actual)):
    return [_salida(r) for r in servicio.listar_por_usuario(usuario.id)]


@app.get("/reservas", response_model=list[ReservaOut], tags=["reservas"],
         summary="Todas las reservas, con filtros (administrador)")
def todas_las_reservas(
    id_sala: int | None = None,
    desde: datetime | None = Query(default=None, examples=["2026-12-01T00:00"]),
    hasta: datetime | None = Query(default=None, examples=["2026-12-31T23:59"]),
    _: UsuarioAutenticado = Depends(requiere_admin),
):
    return [_salida(r) for r in servicio.listar_todas(id_sala, _fecha(desde), _fecha(hasta))]


@app.get("/reservas/{id_reserva}", response_model=ReservaOut, tags=["reservas"], summary="Detalle de una reserva")
def obtener_reserva(id_reserva: int, usuario: UsuarioAutenticado = Depends(usuario_actual)):
    return _salida(servicio.obtener(usuario, id_reserva))


@app.put("/reservas/{id_reserva}", response_model=ReservaOut, tags=["reservas"],
         summary="RF07 · Cambiar el horario de una reserva propia que no ha comenzado")
def modificar_reserva(id_reserva: int, datos: ModificarIn, usuario: UsuarioAutenticado = Depends(requiere_empleado)):
    return _salida(servicio.modificar(usuario, id_reserva, datos.inicio, datos.fin))


@app.delete("/reservas/{id_reserva}", response_model=ReservaOut, tags=["reservas"],
            summary="RF08 · Cancelar una reserva propia que no ha comenzado (403 si no es tuya)")
def cancelar_reserva(id_reserva: int, usuario: UsuarioAutenticado = Depends(requiere_empleado)):
    servicio.cancelar(usuario, id_reserva)
    return _salida(servicio.obtener(usuario, id_reserva))


@app.get("/estadisticas", tags=["estadísticas"],
         summary="RF12 · Ocupación por sala y por franja horaria (administrador)")
def estadisticas(
    desde: datetime | None = Query(default=None, description="Por defecto, hace 7 días"),
    hasta: datetime | None = Query(default=None, description="Por defecto, dentro de 8 días (incluye la semana siguiente)"),
    admin: UsuarioAutenticado = Depends(requiere_admin),
):
    return servicio.estadisticas(admin, _fecha(desde), _fecha(hasta))


# ------------------ Endpoints internos (los usa el servicio de Salas) ------ #
@app.get("/internal/ocupadas", response_model=OcupadasOut, tags=["interno"],
         dependencies=[Depends(requiere_clave_interna)])
def interno_ocupadas(inicio: datetime, fin: datetime):
    return OcupadasOut(salas_ocupadas=servicio.salas_ocupadas(a_hora_local(inicio), a_hora_local(fin)))


@app.post("/internal/salas/{id_sala}/cancelar-reservas", response_model=CanceladasOut, tags=["interno"],
          dependencies=[Depends(requiere_clave_interna)])
def interno_cancelar_reservas_sala(id_sala: int):
    return CanceladasOut(canceladas=servicio.cancelar_por_sala(id_sala))
