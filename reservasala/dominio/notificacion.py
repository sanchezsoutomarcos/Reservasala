"""Notificaciones: clase Notificacion, interfaz INotificador y NotificadorEmail.

Realización de interfaz: NotificadorEmail implementa INotificador. El servicio
de reservas solo conoce la interfaz, así que se pueden añadir otros canales
(SMS, Slack, una llamada HTTP a otro microservicio...) sin cambiar su código.
"""

from __future__ import annotations

import logging
import smtplib
from abc import ABC, abstractmethod
from datetime import datetime
from email.message import EmailMessage

from reservasala.dominio.excepciones import DatosInvalidosError
from reservasala.tiempo import ahora

log = logging.getLogger("reservasala.notificaciones")


class Notificacion:
    def __init__(
        self,
        id: int | None,
        destinatario: str,
        asunto: str,
        mensaje: str,
        fecha_envio: datetime | None = None,
    ):
        if not destinatario or "@" not in destinatario:
            raise DatosInvalidosError("El destinatario de la notificación no es válido")
        if not (asunto or "").strip():
            raise DatosInvalidosError("El asunto de la notificación es obligatorio")
        self.__id = id
        self.__destinatario = destinatario.strip().lower()
        self.__asunto = asunto.strip()
        self.__mensaje = mensaje or ""
        self.__fecha_envio = fecha_envio

    @property
    def id(self) -> int | None:
        return self.__id

    @id.setter
    def id(self, valor: int) -> None:
        self.__id = valor

    @property
    def destinatario(self) -> str:
        return self.__destinatario

    @property
    def asunto(self) -> str:
        return self.__asunto

    @property
    def mensaje(self) -> str:
        return self.__mensaje

    @property
    def fecha_envio(self) -> datetime | None:
        return self.__fecha_envio

    def marcar_enviada(self, fecha: datetime | None = None) -> None:
        self.__fecha_envio = fecha or ahora()

    def esta_enviada(self) -> bool:
        return self.__fecha_envio is not None

    def to_dict(self) -> dict:
        return {
            "id": self.__id,
            "destinatario": self.__destinatario,
            "asunto": self.__asunto,
            "mensaje": self.__mensaje,
            "fecha_envio": self.__fecha_envio.isoformat() if self.__fecha_envio else None,
            "enviada": self.esta_enviada(),
        }


class INotificador(ABC):
    """Interfaz para cualquier canal de notificación."""

    @abstractmethod
    def enviar(self, n: Notificacion) -> bool:
        """Envía la notificación. Devuelve True si se ha enviado correctamente."""


class NotificadorEmail(INotificador):
    """Envía la notificación por correo electrónico (SMTP).

    Si no hay servidor SMTP configurado funciona en modo simulado: registra el
    correo en el log, lo que permite ejecutar el proyecto sin servidor de correo.
    """

    def __init__(self, servidor_smtp: str | None = None, puerto: int = 25,
                 remitente: str = "no-reply@reservasala.com", timeout: float = 5):
        self.__servidor_smtp = servidor_smtp
        self.__puerto = puerto
        self.__remitente = remitente
        self.__timeout = timeout

    @property
    def servidor_smtp(self) -> str | None:
        return self.__servidor_smtp

    @property
    def modo(self) -> str:
        return "smtp" if self.__servidor_smtp else "simulado"

    def enviar(self, n: Notificacion) -> bool:
        if not self.__servidor_smtp:
            log.info("[EMAIL SIMULADO] Para: %s | Asunto: %s\n%s", n.destinatario, n.asunto, n.mensaje)
            n.marcar_enviada()
            return True
        correo = EmailMessage()
        correo["From"] = self.__remitente
        correo["To"] = n.destinatario
        correo["Subject"] = n.asunto
        correo.set_content(n.mensaje)
        try:
            with smtplib.SMTP(self.__servidor_smtp, self.__puerto, timeout=self.__timeout) as smtp:
                smtp.send_message(correo)
        except (OSError, smtplib.SMTPException) as error:
            log.warning("No se pudo enviar el correo a %s: %s", n.destinatario, error)
            return False
        n.marcar_enviada()
        return True
