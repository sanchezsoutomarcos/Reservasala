"""Lógica del microservicio de Reservas.

ServicioReservas (diagrama de clases):
    - gestiona Reservas (las guarda en su propia base de datos)
    - usa un INotificador para avisar al usuario. Aquí se le inyecta un
      NotificadorHTTP, que delega en el microservicio de Notificaciones;
      el servicio no sabe si al final se manda un email, un SMS o un Slack.
"""

import logging
import threading
from datetime import datetime, timedelta

from reservasala.cliente_http import ClienteServicio
from reservasala.dominio import (
    Administrador,
    DatosInvalidosError,
    Empleado,
    Equipamiento,
    INotificador,
    Notificacion,
    OperacionNoPermitidaError,
    PermisoDenegadoError,
    RecursoNoEncontradoError,
    Reserva,
    ReservaSalaError,
    Sala,
    SalaNoDisponibleError,
)
from reservasala.seguridad import UsuarioAutenticado
from reservasala.tiempo import ahora, formato_humano
from servicios.reservas.repositorio import RepositorioReservas

log = logging.getLogger("reservasala.reservas")


class ClienteSalas:
    """Consulta al microservicio de Salas y devuelve objetos de dominio Sala."""

    def __init__(self, cliente: ClienteServicio):
        self._cliente = cliente

    @staticmethod
    def _a_sala(datos: dict) -> Sala:
        sala = Sala(
            id=datos["id"],
            nombre=datos["nombre"],
            capacidad=datos["capacidad"],
            planta=datos.get("planta", 0),
            habilitada=datos.get("habilitada", True),
            id_edificio=datos.get("id_edificio"),
            nombre_edificio=datos.get("nombre_edificio", ""),
        )
        for e in datos.get("equipamiento", []):
            sala.agregar_equipamiento(Equipamiento(e["id"], e["nombre"], e.get("tipo", "general")))
        return sala

    def obtener_sala(self, id_sala: int) -> Sala:
        try:
            return self._a_sala(self._cliente.json("GET", f"/internal/salas/{id_sala}"))
        except RecursoNoEncontradoError as error:
            raise RecursoNoEncontradoError(f"No existe la sala {id_sala}") from error

    def listar_salas(self) -> list[Sala]:
        return [self._a_sala(d) for d in self._cliente.json("GET", "/internal/salas")]


class NotificadorHTTP(INotificador):
    """Implementa INotificador enviando la notificación al microservicio de Notificaciones."""

    def __init__(self, cliente: ClienteServicio):
        self._cliente = cliente

    def enviar(self, n: Notificacion) -> bool:
        try:
            respuesta = self._cliente.json(
                "POST",
                "/internal/notificaciones",
                json={"destinatario": n.destinatario, "asunto": n.asunto, "mensaje": n.mensaje},
            )
        except ReservaSalaError as error:
            # La reserva no debe fallar si el correo no sale: se registra y se sigue (resiliencia)
            log.warning("No se pudo notificar a %s: %s", n.destinatario, error.mensaje)
            return False
        if respuesta and respuesta.get("enviada"):
            n.marcar_enviada()
            return True
        return False


class ServicioReservas:
    # Evita que dos peticiones simultáneas reserven la misma franja (comprobación + inserción atómicas)
    _cerrojo = threading.Lock()

    def __init__(self, repositorio: RepositorioReservas, salas: ClienteSalas, notificador: INotificador):
        self._repo = repositorio
        self._salas = salas
        self._notificador = notificador

    # ---------------------------------------------------------------------- #
    def _sala_con_reservas(self, id_sala: int) -> Sala:
        """Sala del servicio de Salas + sus reservas activas (de nuestra BD) para comprobar disponibilidad."""
        sala = self._salas.obtener_sala(id_sala)
        for reserva in self._repo.activas_de_sala(id_sala):
            sala.registrar_reserva(reserva)
        return sala

    def _empleado_con_reservas(self, usuario: UsuarioAutenticado) -> Empleado:
        """El Empleado del token con sus reservas activas (para la regla de no solaparse consigo mismo)."""
        empleado = Empleado(usuario.id, usuario.nombre, usuario.email)
        for reserva in self._repo.activas_de_usuario(usuario.id):
            empleado.agregar_reserva(reserva)
        return empleado

    def _notificar(self, reserva: Reserva, asunto: str, texto: str) -> None:
        saludo = reserva.nombre_usuario.split(" ")[0] if reserva.nombre_usuario else ""
        mensaje = (
            f"Hola {saludo},\n\n{texto}\n\n"
            f"  · Sala: {reserva.nombre_sala}\n"
            f"  · Fecha: {reserva.inicio:%d/%m/%Y}, de {reserva.inicio:%H:%M} a {reserva.fin:%H:%M}\n"
            f"  · Motivo: {reserva.motivo or '-'}\n"
            f"  · Asistentes: {reserva.num_asistentes}\n"
            f"  · Código de reserva: #{reserva.id}\n\n"
            "Un saludo,\nReservaSala"
        )
        self._notificador.enviar(Notificacion(None, reserva.email_usuario, asunto, mensaje))

    def _propia(self, usuario: UsuarioAutenticado, id_reserva: int) -> Reserva:
        reserva = self._repo.obtener(id_reserva)
        if reserva is None:
            raise RecursoNoEncontradoError(f"No existe la reserva {id_reserva}")
        if reserva.id_usuario != usuario.id:
            raise PermisoDenegadoError("No puedes gestionar una reserva de otro usuario")
        return reserva

    # ------------------------------ RF04 / RF05 ----------------------------- #
    def crear(self, usuario: UsuarioAutenticado, id_sala: int, inicio: datetime, fin: datetime,
              motivo: str = "", num_asistentes: int = 1) -> Reserva:
        if fin - inicio > timedelta(hours=12):
            raise DatosInvalidosError("Una reserva no puede durar más de 12 horas")
        with self._cerrojo:
            sala = self._sala_con_reservas(id_sala)
            empleado = self._empleado_con_reservas(usuario)
            # El dominio valida: fecha futura, capacidad, sala habilitada, solapamientos en la sala
            # y que el empleado no tenga ya otra reserva a esa hora
            reserva = empleado.crear_reserva(sala, inicio, fin, motivo, num_asistentes, ahora=ahora())
            self._repo.crear(reserva)  # estado PENDIENTE
            reserva.confirmar()  # PENDIENTE -> CONFIRMADA
            self._repo.actualizar(reserva)
        log.info("Reserva #%s confirmada: %s %s", reserva.id, reserva.nombre_sala, formato_humano(reserva.inicio))
        self._notificar(reserva, "Reserva confirmada", "Tu reserva se ha confirmado correctamente.")
        return reserva

    # --------------------------------- RF07 --------------------------------- #
    def modificar(self, usuario: UsuarioAutenticado, id_reserva: int, inicio: datetime, fin: datetime) -> Reserva:
        momento = ahora()
        if fin - inicio > timedelta(hours=12):
            raise DatosInvalidosError("Una reserva no puede durar más de 12 horas")
        with self._cerrojo:
            reserva = self._propia(usuario, id_reserva)
            if reserva.ha_comenzado(momento):
                raise OperacionNoPermitidaError("No se puede modificar una reserva que ya ha comenzado")
            if inicio < momento:
                raise DatosInvalidosError("El nuevo horario no puede estar en el pasado")
            sala = self._sala_con_reservas(reserva.id_sala)
            if not sala.esta_disponible(inicio, fin, excluir_reserva=reserva.id):
                raise SalaNoDisponibleError(f"La sala '{sala.nombre}' no está disponible en el nuevo horario")
            otra = self._empleado_con_reservas(usuario).reserva_solapada(inicio, fin, excluir_reserva=reserva.id)
            if otra is not None:
                raise OperacionNoPermitidaError(
                    f"Ya tienes otra reserva en ese horario: {otra.nombre_sala}, "
                    f"de {otra.inicio:%H:%M} a {otra.fin:%H:%M}"
                )
            reserva.modificar(inicio, fin)
            self._repo.actualizar(reserva)
        log.info("Reserva #%s modificada", reserva.id)
        self._notificar(reserva, "Reserva modificada", "Se ha cambiado el horario de tu reserva.")
        return reserva

    # --------------------------------- RF08 --------------------------------- #
    def cancelar(self, usuario: UsuarioAutenticado, id_reserva: int) -> bool:
        reserva = self._propia(usuario, id_reserva)  # 404 / 403 (diagrama de secuencia 3)
        empleado = Empleado(usuario.id, usuario.nombre, usuario.email)
        empleado.agregar_reserva(reserva)
        cancelada = empleado.cancelar_reserva(id_reserva, ahora=ahora())  # comprueba que no ha empezado
        if cancelada:
            self._repo.actualizar(reserva)
            log.info("Reserva #%s cancelada", reserva.id)
            self._notificar(reserva, "Reserva cancelada", "Tu reserva ha sido cancelada.")
        return cancelada

    # --------------------------------- RF06 --------------------------------- #
    def listar_por_usuario(self, id_usuario: int) -> list[Reserva]:
        self._repo.finalizar_vencidas(ahora())
        return self._repo.listar(id_usuario=id_usuario)

    def obtener(self, usuario: UsuarioAutenticado, id_reserva: int) -> Reserva:
        self._repo.finalizar_vencidas(ahora())
        reserva = self._repo.obtener(id_reserva)
        if reserva is None:
            raise RecursoNoEncontradoError(f"No existe la reserva {id_reserva}")
        if reserva.id_usuario != usuario.id and not usuario.es_admin:
            raise PermisoDenegadoError("No puedes ver una reserva de otro usuario")
        return reserva

    def listar_todas(self, id_sala=None, desde=None, hasta=None) -> list[Reserva]:
        self._repo.finalizar_vencidas(ahora())
        return self._repo.listar(id_sala=id_sala, desde=desde, hasta=hasta)

    # --------------------- Usado por el servicio de Salas -------------------- #
    def salas_ocupadas(self, inicio: datetime, fin: datetime) -> list[int]:
        return self._repo.salas_ocupadas(inicio, fin)

    def cancelar_por_sala(self, id_sala: int) -> int:
        """Cuando el administrador elimina una sala se cancelan sus reservas futuras y se avisa."""
        momento = ahora()
        canceladas = 0
        with self._cerrojo:
            for reserva in self._repo.activas_de_sala(id_sala):
                if reserva.ha_comenzado(momento):
                    continue
                reserva.cancelar()
                self._repo.actualizar(reserva)
                canceladas += 1
                self._notificar(reserva, "Reserva cancelada",
                                "Tu reserva se ha cancelado porque la sala ya no está disponible.")
        return canceladas

    # --------------------------------- RF12 --------------------------------- #
    def estadisticas(self, admin: UsuarioAutenticado, desde: datetime | None, hasta: datetime | None) -> dict:
        self._repo.finalizar_vencidas(ahora())
        hoy = ahora().replace(hour=0, minute=0)
        desde = desde or hoy - timedelta(days=7)  # por defecto: última semana y la siguiente
        hasta = hasta or hoy + timedelta(days=8)
        if hasta <= desde:
            raise DatosInvalidosError("El final del periodo debe ser posterior al inicio")
        salas = {s.id: s for s in self._salas.listar_salas()}
        for reserva in self._repo.listar(desde=desde, hasta=hasta):
            if reserva.id_sala in salas:
                salas[reserva.id_sala].registrar_reserva(reserva)
        administrador = Administrador(admin.id, admin.nombre, admin.email)
        return administrador.ver_estadisticas(list(salas.values()), desde, hasta)
