"""Microservicio de Salas: edificios, salas, equipamiento y consulta de disponibilidad."""

from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import Depends, FastAPI, Query, status
from pydantic import BaseModel, Field, field_validator

from reservasala.api import crear_app
from reservasala.cliente_http import ClienteServicio
from reservasala.config import config
from reservasala.dominio import Edificio, Sala
from reservasala.seguridad import UsuarioAutenticado, requiere_admin, requiere_clave_interna, usuario_actual
from reservasala.tiempo import a_hora_local
from servicios.salas.repositorio import RepositorioSalas
from servicios.salas.service import GestorSalas

gestor = GestorSalas(RepositorioSalas(), ClienteServicio("reservas", config.RESERVAS_URL))


@asynccontextmanager
async def ciclo_de_vida(_: FastAPI):
    gestor.cargar_datos_demo()
    yield


app = crear_app(
    "salas",
    "ReservaSala · Servicio de Salas",
    "Alta, baja y modificación de edificios, salas y equipamiento; consulta de disponibilidad.",
    lifespan=ciclo_de_vida,
)


# ----------------------------- Esquemas ----------------------------------- #
class EquipamientoOut(BaseModel):
    id: int
    nombre: str
    tipo: str


class SalaOut(BaseModel):
    id: int
    nombre: str
    capacidad: int
    planta: int
    habilitada: bool
    id_edificio: int
    nombre_edificio: str
    equipamiento: list[EquipamientoOut]


class EdificioOut(BaseModel):
    id: int
    nombre: str
    direccion: str
    salas: list[SalaOut] = []


class EdificioIn(BaseModel):
    nombre: str = Field(min_length=2, max_length=80, examples=["Edificio Sur"])
    direccion: str = Field(default="", max_length=150, examples=["Calle Alcalá 50, Madrid"])


class EdificioUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=80)
    direccion: str | None = Field(default=None, max_length=150)


class SalaIn(BaseModel):
    id_edificio: int
    nombre: str = Field(min_length=2, max_length=80, examples=["Sala Neptuno"])
    capacidad: int = Field(ge=1, le=500, examples=[10])
    planta: int = Field(default=0, ge=-5, le=100)
    equipamiento_ids: list[int] = Field(default_factory=list, examples=[[1, 3]])


class SalaUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=80)
    capacidad: int | None = Field(default=None, ge=1, le=500)
    planta: int | None = Field(default=None, ge=-5, le=100)


class HabilitadaIn(BaseModel):
    habilitada: bool


class EquipamientoIn(BaseModel):
    nombre: str = Field(min_length=2, max_length=60, examples=["Altavoces"])
    tipo: str = Field(default="general", max_length=40, examples=["audiovisual"])


class EliminadoOut(BaseModel):
    eliminado: bool = True
    reservas_canceladas: int


class _Franja(BaseModel):
    inicio: datetime
    fin: datetime

    @field_validator("inicio", "fin")
    @classmethod
    def _local(cls, v: datetime) -> datetime:
        return a_hora_local(v)


def _sala(s: Sala) -> SalaOut:
    return SalaOut(**s.to_dict())


def _edificio(e: Edificio) -> EdificioOut:
    return EdificioOut(**e.to_dict())


def _lista(texto: str | None) -> list[str]:
    return [t.strip() for t in (texto or "").split(",") if t.strip()]


# ------------------------------ Edificios --------------------------------- #
@app.get("/edificios", response_model=list[EdificioOut], tags=["edificios"], summary="Listar edificios y sus salas")
def listar_edificios(_: UsuarioAutenticado = Depends(usuario_actual)):
    return [_edificio(e) for e in gestor.listar_edificios()]


@app.post("/edificios", response_model=EdificioOut, status_code=status.HTTP_201_CREATED, tags=["edificios"],
          summary="RF10 · Crear edificio (administrador)")
def crear_edificio(datos: EdificioIn, _: UsuarioAutenticado = Depends(requiere_admin)):
    return _edificio(gestor.crear_edificio(datos.nombre, datos.direccion))


@app.put("/edificios/{id_edificio}", response_model=EdificioOut, tags=["edificios"],
         summary="RF10 · Modificar edificio (administrador)")
def modificar_edificio(id_edificio: int, datos: EdificioUpdate, _: UsuarioAutenticado = Depends(requiere_admin)):
    return _edificio(gestor.modificar_edificio(id_edificio, datos.nombre, datos.direccion))


@app.delete("/edificios/{id_edificio}", response_model=EliminadoOut, tags=["edificios"],
            summary="RF10 · Eliminar edificio y sus salas (administrador)")
def eliminar_edificio(id_edificio: int, admin: UsuarioAutenticado = Depends(requiere_admin)):
    return EliminadoOut(reservas_canceladas=gestor.eliminar_edificio(admin, id_edificio))


# -------------------------------- Salas ----------------------------------- #
@app.get("/salas/disponibles", response_model=list[SalaOut], tags=["salas"],
         summary="RF03 · Salas libres en una franja (filtros: capacidad y equipamiento)")
def salas_disponibles(
    inicio: datetime = Query(examples=["2026-12-14T10:00"]),
    fin: datetime = Query(examples=["2026-12-14T11:00"]),
    capacidad: int | None = Query(default=None, ge=1, description="Capacidad mínima"),
    equipamiento: str | None = Query(default=None, description="Lista separada por comas, p. ej. Proyector,Pizarra"),
    id_edificio: int | None = None,
    _: UsuarioAutenticado = Depends(usuario_actual),
):
    franja = _Franja(inicio=inicio, fin=fin)
    salas = gestor.disponibles(franja.inicio, franja.fin, capacidad, _lista(equipamiento), id_edificio)
    return [_sala(s) for s in salas]


@app.get("/salas", response_model=list[SalaOut], tags=["salas"], summary="Listar salas con filtros")
def listar_salas(
    id_edificio: int | None = None,
    capacidad_min: int | None = Query(default=None, ge=1),
    equipamiento: str | None = Query(default=None, description="Lista separada por comas"),
    incluir_deshabilitadas: bool = Query(default=False, description="Solo tiene efecto para administradores"),
    usuario: UsuarioAutenticado = Depends(usuario_actual),
):
    salas = gestor.listar_salas(id_edificio, capacidad_min, _lista(equipamiento),
                                incluir_deshabilitadas and usuario.es_admin)
    return [_sala(s) for s in salas]


@app.get("/salas/{id_sala}", response_model=SalaOut, tags=["salas"], summary="Detalle de una sala")
def obtener_sala(id_sala: int, _: UsuarioAutenticado = Depends(usuario_actual)):
    return _sala(gestor.obtener_sala(id_sala))


@app.post("/salas", response_model=SalaOut, status_code=status.HTTP_201_CREATED, tags=["salas"],
          summary="RF10 · Crear sala (administrador)")
def crear_sala(datos: SalaIn, admin: UsuarioAutenticado = Depends(requiere_admin)):
    campos = datos.model_dump(exclude={"id_edificio", "equipamiento_ids"})
    return _sala(gestor.crear_sala(admin, datos.id_edificio, campos, datos.equipamiento_ids))


@app.put("/salas/{id_sala}", response_model=SalaOut, tags=["salas"], summary="RF10 · Modificar sala (administrador)")
def modificar_sala(id_sala: int, datos: SalaUpdate, admin: UsuarioAutenticado = Depends(requiere_admin)):
    return _sala(gestor.modificar_sala(admin, id_sala, datos.model_dump(exclude_none=True)))


@app.patch("/salas/{id_sala}/habilitada", response_model=SalaOut, tags=["salas"],
           summary="RF10 · Habilitar o deshabilitar sala (administrador)")
def habilitar_sala(id_sala: int, datos: HabilitadaIn, _: UsuarioAutenticado = Depends(requiere_admin)):
    return _sala(gestor.cambiar_habilitada(id_sala, datos.habilitada))


@app.delete("/salas/{id_sala}", response_model=EliminadoOut, tags=["salas"],
            summary="RF10 · Eliminar sala y cancelar sus reservas futuras (administrador)")
def eliminar_sala(id_sala: int, admin: UsuarioAutenticado = Depends(requiere_admin)):
    return EliminadoOut(reservas_canceladas=gestor.eliminar_sala(admin, id_sala))


@app.put("/salas/{id_sala}/equipamiento/{id_equipamiento}", response_model=SalaOut, tags=["equipamiento"],
         summary="Asignar equipamiento a una sala (administrador)")
def asignar_equipamiento(id_sala: int, id_equipamiento: int, _: UsuarioAutenticado = Depends(requiere_admin)):
    return _sala(gestor.asignar_equipamiento(id_sala, id_equipamiento))


@app.delete("/salas/{id_sala}/equipamiento/{id_equipamiento}", response_model=SalaOut, tags=["equipamiento"],
            summary="Quitar equipamiento de una sala (administrador)")
def quitar_equipamiento(id_sala: int, id_equipamiento: int, _: UsuarioAutenticado = Depends(requiere_admin)):
    return _sala(gestor.quitar_equipamiento(id_sala, id_equipamiento))


# ----------------------------- Equipamiento -------------------------------- #
@app.get("/equipamiento", response_model=list[EquipamientoOut], tags=["equipamiento"],
         summary="Listar el equipamiento disponible")
def listar_equipamiento(_: UsuarioAutenticado = Depends(usuario_actual)):
    return [EquipamientoOut(**e.to_dict()) for e in gestor.listar_equipamiento()]


@app.post("/equipamiento", response_model=EquipamientoOut, status_code=status.HTTP_201_CREATED,
          tags=["equipamiento"], summary="RF10 · Crear equipamiento (administrador)")
def crear_equipamiento(datos: EquipamientoIn, _: UsuarioAutenticado = Depends(requiere_admin)):
    return EquipamientoOut(**gestor.crear_equipamiento(datos.nombre, datos.tipo).to_dict())


@app.delete("/equipamiento/{id_equipamiento}", status_code=status.HTTP_204_NO_CONTENT, tags=["equipamiento"],
            summary="RF10 · Eliminar equipamiento (administrador)")
def eliminar_equipamiento(id_equipamiento: int, _: UsuarioAutenticado = Depends(requiere_admin)):
    gestor.eliminar_equipamiento(id_equipamiento)


# --------------- Endpoints internos (los usa el servicio de Reservas) ------ #
@app.get("/internal/salas", response_model=list[SalaOut], tags=["interno"],
         dependencies=[Depends(requiere_clave_interna)])
def interno_listar_salas():
    return [_sala(s) for s in gestor.listar_salas(incluir_deshabilitadas=True)]


@app.get("/internal/salas/{id_sala}", response_model=SalaOut, tags=["interno"],
         dependencies=[Depends(requiere_clave_interna)])
def interno_obtener_sala(id_sala: int):
    return _sala(gestor.obtener_sala(id_sala))
