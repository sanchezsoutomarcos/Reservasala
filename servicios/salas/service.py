"""Lógica del microservicio de Salas: edificios, salas, equipamiento y disponibilidad."""

import logging
from datetime import datetime

from reservasala.cliente_http import ClienteServicio
from reservasala.config import config
from reservasala.dominio import (
    Administrador,
    DatosInvalidosError,
    Edificio,
    Equipamiento,
    RecursoNoEncontradoError,
    Sala,
)
from reservasala.seguridad import UsuarioAutenticado
from reservasala.tiempo import a_texto
from servicios.salas.repositorio import RepositorioSalas

log = logging.getLogger("reservasala.salas")


def _como_admin(usuario: UsuarioAutenticado) -> Administrador:
    """Reconstruye el objeto de dominio Administrador a partir del token."""
    return Administrador(usuario.id, usuario.nombre, usuario.email)


class GestorSalas:
    def __init__(self, repositorio: RepositorioSalas, cliente_reservas: ClienteServicio):
        self._repo = repositorio
        self._reservas = cliente_reservas

    # ------------------------------ Consultas ---------------------------- #
    def listar_edificios(self) -> list[Edificio]:
        return self._repo.listar_edificios()

    def obtener_edificio(self, id_edificio: int) -> Edificio:
        edificio = self._repo.obtener_edificio(id_edificio)
        if edificio is None:
            raise RecursoNoEncontradoError(f"No existe el edificio {id_edificio}")
        return edificio

    def obtener_sala(self, id_sala: int) -> Sala:
        sala = self._repo.obtener_sala(id_sala)
        if sala is None:
            raise RecursoNoEncontradoError(f"No existe la sala {id_sala}")
        return sala

    def listar_salas(self, id_edificio=None, capacidad_min=None, equipamiento=None,
                     incluir_deshabilitadas=False) -> list[Sala]:
        salas = self._repo.listar_salas(id_edificio, capacidad_min, incluir_deshabilitadas)
        if equipamiento:
            salas = [s for s in salas if s.tiene_equipamiento(equipamiento)]
        return salas

    # RF03 - Salas libres en una franja, filtrando por capacidad y equipamiento
    def disponibles(self, inicio: datetime, fin: datetime, capacidad: int | None = None,
                    equipamiento: list[str] | None = None, id_edificio: int | None = None) -> list[Sala]:
        if fin <= inicio:
            raise DatosInvalidosError("La hora de fin debe ser posterior a la de inicio")
        candidatas = self.listar_salas(id_edificio, capacidad, equipamiento)
        if not candidatas:
            return []
        # El servicio de Reservas es el dueño de las reservas: le preguntamos qué salas están ocupadas
        ocupadas = self._reservas.json(
            "GET", "/internal/ocupadas", params={"inicio": a_texto(inicio), "fin": a_texto(fin)}
        )
        ids_ocupadas = set(ocupadas.get("salas_ocupadas", []))
        return [s for s in candidatas if s.id not in ids_ocupadas]

    # --------------------------- Edificios (RF10) ------------------------ #
    def crear_edificio(self, nombre: str, direccion: str) -> Edificio:
        edificio = self._repo.crear_edificio(Edificio(None, nombre, direccion))
        log.info("Edificio creado: %s", edificio.nombre)
        return edificio

    def modificar_edificio(self, id_edificio: int, nombre: str | None, direccion: str | None) -> Edificio:
        edificio = self.obtener_edificio(id_edificio)
        if nombre and any(
            e.id != id_edificio and e.nombre.lower() == nombre.strip().lower() for e in self._repo.listar_edificios()
        ):
            raise DatosInvalidosError(f"Ya existe un edificio llamado '{nombre.strip()}'")
        edificio.actualizar(nombre, direccion)
        self._repo.actualizar_edificio(edificio)
        return self.obtener_edificio(id_edificio)

    def eliminar_edificio(self, admin: UsuarioAutenticado, id_edificio: int) -> int:
        """Composición: eliminar el edificio elimina sus salas (y cancela sus reservas futuras)."""
        edificio = self.obtener_edificio(id_edificio)
        canceladas = 0
        for sala in edificio.listar_salas():
            canceladas += self._cancelar_reservas_de_sala(sala.id)
        self._repo.eliminar_edificio(id_edificio)
        log.info("Edificio %s eliminado por %s (%d reservas canceladas)", edificio.nombre, admin.email, canceladas)
        return canceladas

    # ----------------------------- Salas (RF10) -------------------------- #
    def crear_sala(self, admin: UsuarioAutenticado, id_edificio: int, datos: dict,
                   ids_equipamiento: list[int]) -> Sala:
        edificio = self.obtener_edificio(id_edificio)
        sala = _como_admin(admin).crear_sala(edificio, datos)  # valida nombre único y datos
        for id_eq in ids_equipamiento:
            sala.agregar_equipamiento(self._obtener_equipamiento(id_eq))
        self._repo.crear_sala(sala)
        log.info("Sala creada: %s en %s", sala.nombre, edificio.nombre)
        return self.obtener_sala(sala.id)

    def modificar_sala(self, admin: UsuarioAutenticado, id_sala: int, datos: dict) -> Sala:
        sala = self.obtener_sala(id_sala)
        edificio = self.obtener_edificio(sala.id_edificio)
        nuevo_nombre = datos.get("nombre")
        if nuevo_nombre and any(
            s.nombre.lower() == nuevo_nombre.strip().lower() and s.id != id_sala for s in edificio.listar_salas()
        ):
            raise DatosInvalidosError(f"Ya existe una sala llamada '{nuevo_nombre}' en el edificio")
        sala = _como_admin(admin).modificar_sala(edificio, id_sala, datos)
        self._repo.actualizar_sala(sala)
        return self.obtener_sala(id_sala)

    def cambiar_habilitada(self, id_sala: int, habilitada: bool) -> Sala:
        sala = self.obtener_sala(id_sala)
        sala.habilitar() if habilitada else sala.deshabilitar()
        self._repo.actualizar_sala(sala)
        return sala

    def eliminar_sala(self, admin: UsuarioAutenticado, id_sala: int) -> int:
        sala = self.obtener_sala(id_sala)
        edificio = self.obtener_edificio(sala.id_edificio)
        canceladas = self._cancelar_reservas_de_sala(id_sala)
        _como_admin(admin).eliminar_sala(edificio, id_sala)
        self._repo.eliminar_sala(id_sala)
        log.info("Sala %s eliminada por %s (%d reservas canceladas)", sala.nombre, admin.email, canceladas)
        return canceladas

    def _cancelar_reservas_de_sala(self, id_sala: int) -> int:
        respuesta = self._reservas.json("POST", f"/internal/salas/{id_sala}/cancelar-reservas")
        return int(respuesta.get("canceladas", 0)) if respuesta else 0

    # --------------------------- Equipamiento ---------------------------- #
    def listar_equipamiento(self) -> list[Equipamiento]:
        return self._repo.listar_equipamiento()

    def _obtener_equipamiento(self, id_equipamiento: int) -> Equipamiento:
        equipo = self._repo.obtener_equipamiento(id_equipamiento)
        if equipo is None:
            raise RecursoNoEncontradoError(f"No existe el equipamiento {id_equipamiento}")
        return equipo

    def crear_equipamiento(self, nombre: str, tipo: str) -> Equipamiento:
        return self._repo.crear_equipamiento(Equipamiento(None, nombre, tipo))

    def eliminar_equipamiento(self, id_equipamiento: int) -> None:
        self._obtener_equipamiento(id_equipamiento)
        self._repo.eliminar_equipamiento(id_equipamiento)

    def asignar_equipamiento(self, id_sala: int, id_equipamiento: int) -> Sala:
        sala = self.obtener_sala(id_sala)
        sala.agregar_equipamiento(self._obtener_equipamiento(id_equipamiento))
        self._repo.asignar_equipamiento(id_sala, id_equipamiento)
        return self.obtener_sala(id_sala)

    def quitar_equipamiento(self, id_sala: int, id_equipamiento: int) -> Sala:
        sala = self.obtener_sala(id_sala)
        if not sala.quitar_equipamiento(id_equipamiento):
            raise RecursoNoEncontradoError("La sala no tiene ese equipamiento")
        self._repo.quitar_equipamiento(id_sala, id_equipamiento)
        return self.obtener_sala(id_sala)

    # ------------------------ Datos de demostración ---------------------- #
    def cargar_datos_demo(self) -> None:
        if not config.SEED_DEMO or self._repo.contar_edificios() > 0:
            return
        equipos = {
            nombre: self._repo.crear_equipamiento(Equipamiento(None, nombre, tipo))
            for nombre, tipo in [
                ("Proyector", "audiovisual"),
                ("Pantalla TV", "audiovisual"),
                ("Videoconferencia", "audiovisual"),
                ("Pizarra", "mobiliario"),
            ]
        }
        catalogo = {
            ("Sede Central", "Calle Gran Vía 1, Madrid"): [
                ("Sala Atenea", 4, 1, ["Pantalla TV"]),
                ("Sala Hermes", 8, 1, ["Proyector", "Pizarra"]),
                ("Sala Ágora", 12, 2, ["Videoconferencia", "Pantalla TV"]),
                ("Sala Olimpo", 20, 2, ["Proyector", "Videoconferencia", "Pizarra"]),
            ],
            ("Edificio Norte", "Paseo de la Castellana 200, Madrid"): [
                ("Sala Delta", 6, 0, ["Pizarra"]),
                ("Sala Orión", 10, 3, ["Proyector", "Videoconferencia"]),
            ],
        }
        for (nombre, direccion), salas in catalogo.items():
            edificio = self._repo.crear_edificio(Edificio(None, nombre, direccion))
            for nombre_sala, capacidad, planta, equipamiento in salas:
                sala = Sala(None, nombre_sala, capacidad, planta, id_edificio=edificio.id)
                for e in equipamiento:
                    sala.agregar_equipamiento(equipos[e])
                self._repo.crear_sala(sala)
        log.info("Datos de demostración cargados (2 edificios, 6 salas)")
