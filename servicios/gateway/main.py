"""API Gateway: punto de entrada único de ReservaSala (puerto 8000).

Para cada petición:
    1. Decide a qué microservicio va según el prefijo de la ruta.
    2. Si la ruta no es pública, valida el token JWT con el servicio de
       Autenticación (firma, caducidad y que la cuenta siga activa).
    3. Reenvía la petición al microservicio y devuelve su respuesta.

Además:
    - Bloquea las rutas /internal/* (solo las usan los microservicios entre sí).
    - Sirve la documentación Swagger unificada de todos los servicios en /docs.
    - Sirve el cliente web en /.
"""

from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, JSONResponse, Response

from reservasala import __version__
from reservasala.api import crear_app
from reservasala.config import config

SERVICIOS = {
    "auth": config.AUTH_URL.rstrip("/"),
    "salas": config.SALAS_URL.rstrip("/"),
    "reservas": config.RESERVAS_URL.rstrip("/"),
    "notificaciones": config.NOTIFICACIONES_URL.rstrip("/"),
}

# Tabla de enrutado: prefijo de la ruta -> microservicio
RUTAS = {
    "/auth": "auth",
    "/usuarios": "auth",
    "/edificios": "salas",
    "/salas": "salas",
    "/equipamiento": "salas",
    "/reservas": "reservas",
    "/estadisticas": "reservas",
    "/notificaciones": "notificaciones",
}

# Las únicas rutas que no exigen token (RNF01)
RUTAS_PUBLICAS = {("POST", "/auth/registro"), ("POST", "/auth/login")}

# Cabeceras que no se reenvían (hop-by-hop o que solo puede poner el gateway)
CABECERAS_EXCLUIDAS = {
    "host", "content-length", "connection", "keep-alive", "transfer-encoding", "upgrade",
    "x-internal-key", "x-usuario-id", "x-usuario-rol", "x-usuario-email",
}

ESTATICOS = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def ciclo_de_vida(aplicacion: FastAPI):
    aplicacion.state.http = httpx.AsyncClient(timeout=config.TIMEOUT_HTTP)
    yield
    await aplicacion.state.http.aclose()


app = crear_app(
    "gateway",
    "ReservaSala · API Gateway",
    "Punto de entrada único: valida el JWT y enruta cada petición al microservicio correspondiente.",
    lifespan=ciclo_de_vida,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


@app.middleware("http")
async def cabeceras_seguridad(request: Request, call_next):
    respuesta = await call_next(request)
    respuesta.headers["X-Content-Type-Options"] = "nosniff"
    respuesta.headers["X-Frame-Options"] = "DENY"
    respuesta.headers["Referrer-Policy"] = "no-referrer"
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


def _error(codigo: int, mensaje: str) -> JSONResponse:
    return JSONResponse(status_code=codigo, content={"detail": mensaje})


def _servicio_destino(ruta: str) -> str | None:
    for prefijo, servicio in RUTAS.items():
        if ruta == prefijo or ruta.startswith(prefijo + "/"):
            return servicio
    return None


# ------------------------------ Cliente web --------------------------------- #
@app.get("/", include_in_schema=False)
def cliente_web():
    return FileResponse(ESTATICOS / "index.html", media_type="text/html")


# ----------------------- Documentación unificada ---------------------------- #
@app.get("/openapi.json", include_in_schema=False)
async def openapi_unificado(request: Request):
    especificacion = {
        "openapi": "3.1.0",
        "info": {
            "title": "ReservaSala API",
            "version": __version__,
            "description": (
                "API REST de ReservaSala servida a través del **API Gateway**.\n\n"
                "1. `POST /auth/login` con `admin@reservasala.com` / `Admin1234` "
                "o `ana@empresa.com` / `Empleado123`.\n"
                "2. Copia el `access_token` y pulsa **Authorize**.\n\n"
                "Todas las rutas, salvo registro e inicio de sesión, exigen el token JWT (caduca a los 30 min)."
            ),
        },
        "paths": {},
        "components": {"schemas": {}, "securitySchemes": {}},
    }
    for nombre, url in SERVICIOS.items():
        try:
            datos = (await request.app.state.http.get(f"{url}/openapi.json")).json()
        except (httpx.HTTPError, ValueError):
            especificacion["info"]["description"] += f"\n\n> ⚠️ El servicio de **{nombre}** no está disponible."
            continue
        for ruta, operaciones in datos.get("paths", {}).items():
            if ruta.startswith("/internal") or ruta == "/salud":
                continue  # las rutas internas no se publican
            especificacion["paths"][ruta] = operaciones
        componentes = datos.get("components", {})
        especificacion["components"]["schemas"].update(componentes.get("schemas", {}))
        especificacion["components"]["securitySchemes"].update(componentes.get("securitySchemes", {}))
    return especificacion


@app.get("/docs", include_in_schema=False)
def documentacion():
    return get_swagger_ui_html(openapi_url="/openapi.json", title="ReservaSala · API (Swagger)")


@app.get("/salud/servicios", include_in_schema=False)
async def salud_servicios(request: Request):
    estado = {}
    for nombre, url in SERVICIOS.items():
        try:
            r = await request.app.state.http.get(f"{url}/salud", timeout=2)
            estado[nombre] = "ok" if r.status_code == 200 else f"error {r.status_code}"
        except httpx.HTTPError:
            estado[nombre] = "caído"
    todos_ok = all(v == "ok" for v in estado.values())
    return JSONResponse(status_code=200 if todos_ok else 503, content={"gateway": "ok", "servicios": estado})


# ------------------------------- Proxy -------------------------------------- #
async def _validar_token(request: Request) -> dict | JSONResponse:
    """Delegamos la validación en el servicio de Autenticación (diagramas de secuencia)."""
    autorizacion = request.headers.get("authorization", "")
    esquema, _, token = autorizacion.partition(" ")
    if esquema.lower() != "bearer" or not token.strip():
        return JSONResponse(
            status_code=401,
            content={"detail": "No autenticado: falta la cabecera 'Authorization: Bearer <token>'"},
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        r = await request.app.state.http.post(
            f"{SERVICIOS['auth']}/internal/verificar",
            json={"token": token.strip()},
            headers={"X-Internal-Key": config.INTERNAL_API_KEY},
        )
    except httpx.HTTPError:
        return _error(503, "El servicio de autenticación no está disponible")
    if r.status_code != 200:
        return JSONResponse(status_code=r.status_code, content=r.json(), headers={"WWW-Authenticate": "Bearer"})
    return r.json()


@app.api_route("/{ruta:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
async def proxy(ruta: str, request: Request):
    ruta = "/" + ruta
    if ".." in ruta.split("/") or "//" in ruta:
        return _error(400, "Ruta no válida")
    if ruta.startswith("/internal"):
        return _error(404, "Ruta no encontrada")
    servicio = _servicio_destino(ruta)
    if servicio is None:
        return _error(404, "Ruta no encontrada")

    cabeceras = {k: v for k, v in request.headers.items() if k.lower() not in CABECERAS_EXCLUIDAS}
    if (request.method, ruta) not in RUTAS_PUBLICAS:
        verificado = await _validar_token(request)
        if isinstance(verificado, JSONResponse):
            return verificado
        # Información útil para los servicios y la trazabilidad (los servicios re-verifican el JWT)
        cabeceras["X-Usuario-Id"] = str(verificado["id_usuario"])
        cabeceras["X-Usuario-Rol"] = verificado["rol"]

    url = f"{SERVICIOS[servicio]}{ruta}"
    if request.url.query:
        url += f"?{request.url.query}"
    try:
        respuesta = await request.app.state.http.request(
            request.method, url, content=await request.body(), headers=cabeceras
        )
    except httpx.HTTPError:
        return _error(503, f"El servicio de {servicio} no está disponible")

    reenviar = {k: v for k, v in respuesta.headers.items() if k.lower() in ("content-type", "www-authenticate")}
    return Response(content=respuesta.content, status_code=respuesta.status_code, headers=reenviar)
