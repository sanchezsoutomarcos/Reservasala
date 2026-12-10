"""Fábrica de aplicaciones FastAPI común a todos los microservicios.

- Traduce las excepciones del dominio a respuestas HTTP con su código.
- Añade el endpoint de salud GET /salud (lo usan Docker y el gateway).
- Configura el log de cada petición.
"""

import logging
import sqlite3
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from reservasala import __version__
from reservasala.dominio import ReservaSalaError, TokenInvalidoError


def configurar_log(nombre_servicio: str) -> logging.Logger:
    logging.basicConfig(
        level=logging.INFO,
        format=f"%(asctime)s [{nombre_servicio}] %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    return logging.getLogger(f"reservasala.{nombre_servicio}")


def crear_app(nombre_servicio: str, titulo: str, descripcion: str, **kwargs) -> FastAPI:
    log = configurar_log(nombre_servicio)
    app = FastAPI(title=titulo, description=descripcion, version=__version__, **kwargs)

    @app.exception_handler(ReservaSalaError)
    async def _error_dominio(_: Request, error: ReservaSalaError) -> JSONResponse:
        cabeceras = {"WWW-Authenticate": "Bearer"} if isinstance(error, TokenInvalidoError) else None
        return JSONResponse(status_code=error.codigo_http, content={"detail": error.mensaje}, headers=cabeceras)

    @app.exception_handler(sqlite3.IntegrityError)
    async def _error_integridad(_: Request, error: sqlite3.IntegrityError) -> JSONResponse:
        log.warning("Restricción de la base de datos: %s", error)
        return JSONResponse(status_code=409, content={"detail": "Los datos entran en conflicto con otros ya guardados"})

    @app.middleware("http")
    async def _log_peticiones(request: Request, call_next):
        inicio = time.perf_counter()
        respuesta = await call_next(request)
        ms = (time.perf_counter() - inicio) * 1000
        if request.url.path != "/salud":
            log.info("%s %s -> %s (%.0f ms)", request.method, request.url.path, respuesta.status_code, ms)
        return respuesta

    @app.get("/salud", tags=["salud"], summary="Comprueba que el servicio está en marcha")
    def salud() -> dict:
        return {"servicio": nombre_servicio, "estado": "ok", "version": __version__}

    return app
