"""Microservicio de Notificaciones: envía los correos de confirmación, modificación y cancelación (RF09).

Usa NotificadorEmail (implementación de la interfaz INotificador). En Docker
envía los correos al servidor SMTP de pruebas Mailpit (http://localhost:8025);
sin servidor SMTP configurado trabaja en modo simulado (los muestra en el log).
Todas las notificaciones quedan registradas en la base de datos del servicio.
"""

from datetime import datetime

from fastapi import Depends, Query, status
from pydantic import BaseModel, EmailStr, Field

from reservasala.api import crear_app
from reservasala.config import config
from reservasala.dominio import Notificacion, NotificadorEmail
from reservasala.seguridad import UsuarioAutenticado, requiere_admin, requiere_clave_interna, usuario_actual
from servicios.notificaciones.repositorio import RepositorioNotificaciones
from servicios.notificaciones.service import ServicioNotificaciones

notificador_email = NotificadorEmail(config.SMTP_HOST, config.SMTP_PORT, config.SMTP_REMITENTE)
servicio = ServicioNotificaciones(
    RepositorioNotificaciones(), notificador_email, f"email ({notificador_email.modo})"
)

app = crear_app(
    "notificaciones",
    "ReservaSala · Servicio de Notificaciones",
    "Envío de correos de confirmación, modificación y cancelación de reservas.",
)


class NotificacionIn(BaseModel):
    destinatario: EmailStr
    asunto: str = Field(min_length=1, max_length=150)
    mensaje: str = Field(default="", max_length=5000)


class NotificacionOut(BaseModel):
    id: int
    destinatario: str
    asunto: str
    mensaje: str
    fecha_envio: datetime | None
    enviada: bool
    canal: str


def _salida(par: tuple[Notificacion, str]) -> NotificacionOut:
    notificacion, canal = par
    return NotificacionOut(**notificacion.to_dict(), canal=canal)


@app.get("/notificaciones/mias", response_model=list[NotificacionOut], tags=["notificaciones"],
         summary="Correos que me ha enviado el sistema")
def mis_notificaciones(usuario: UsuarioAutenticado = Depends(usuario_actual)):
    return [_salida(p) for p in servicio.listar(usuario.email, 50)]


@app.get("/notificaciones", response_model=list[NotificacionOut], tags=["notificaciones"],
         summary="Historial de notificaciones enviadas (administrador)")
def todas(limite: int = Query(default=100, ge=1, le=500), _: UsuarioAutenticado = Depends(requiere_admin)):
    return [_salida(p) for p in servicio.listar(None, limite)]


@app.post("/internal/notificaciones", response_model=NotificacionOut, status_code=status.HTTP_201_CREATED,
          tags=["interno"], dependencies=[Depends(requiere_clave_interna)],
          summary="Enviar una notificación (lo usa el servicio de Reservas)")
def enviar(datos: NotificacionIn):
    notificacion = servicio.enviar(datos.destinatario, datos.asunto, datos.mensaje)
    return _salida((notificacion, f"email ({notificador_email.modo})"))
