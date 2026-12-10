"""Comunicación síncrona REST/JSON entre microservicios (RNF04)."""

import logging

import httpx

from reservasala.config import config
from reservasala.dominio import RecursoNoEncontradoError, ReservaSalaError, ServicioNoDisponibleError

log = logging.getLogger("reservasala.http")


class ClienteServicio:
    """Cliente HTTP hacia otro microservicio usando la clave interna."""

    def __init__(self, nombre: str, url_base: str, timeout: float | None = None):
        self._nombre = nombre
        self._url_base = url_base.rstrip("/")
        self._timeout = timeout or config.TIMEOUT_HTTP

    def peticion(self, metodo: str, ruta: str, **kwargs) -> httpx.Response:
        cabeceras = kwargs.pop("headers", {}) or {}
        cabeceras["X-Internal-Key"] = config.INTERNAL_API_KEY
        try:
            with httpx.Client(timeout=self._timeout) as cliente:
                return cliente.request(metodo, f"{self._url_base}{ruta}", headers=cabeceras, **kwargs)
        except httpx.HTTPError as error:
            log.error("El servicio de %s no responde (%s %s): %s", self._nombre, metodo, ruta, error)
            raise ServicioNoDisponibleError(
                f"El servicio de {self._nombre} no está disponible en este momento"
            ) from error

    def json(self, metodo: str, ruta: str, **kwargs):
        """Hace la petición y devuelve el JSON, traduciendo los errores HTTP a errores de dominio."""
        respuesta = self.peticion(metodo, ruta, **kwargs)
        if respuesta.status_code == 404:
            raise RecursoNoEncontradoError(_detalle(respuesta, "Recurso no encontrado"))
        if respuesta.status_code >= 400:
            error = ReservaSalaError(_detalle(respuesta, f"Error en el servicio de {self._nombre}"))
            error.codigo_http = respuesta.status_code if respuesta.status_code < 500 else 502
            raise error
        return respuesta.json() if respuesta.content else None


def _detalle(respuesta: httpx.Response, por_defecto: str) -> str:
    try:
        return respuesta.json().get("detail", por_defecto)
    except ValueError:
        return por_defecto
