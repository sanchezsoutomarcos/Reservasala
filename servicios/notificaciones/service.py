"""Lógica del microservicio de Notificaciones."""

from reservasala.dominio import INotificador, Notificacion
from servicios.notificaciones.repositorio import RepositorioNotificaciones


class ServicioNotificaciones:
    def __init__(self, repositorio: RepositorioNotificaciones, notificador: INotificador, canal: str):
        self._repo = repositorio
        self._notificador = notificador
        self._canal = canal

    def enviar(self, destinatario: str, asunto: str, mensaje: str) -> Notificacion:
        notificacion = Notificacion(None, destinatario, asunto, mensaje)
        self._notificador.enviar(notificacion)  # si falla, fecha_envio queda vacía
        return self._repo.guardar(notificacion, self._canal)

    def listar(self, destinatario: str | None = None, limite: int = 100):
        return self._repo.listar(destinatario, limite)
