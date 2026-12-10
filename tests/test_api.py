"""Tests de integración: levanta los 5 microservicios en puertos libres y prueba la API
completa a través del API Gateway (igual que la usaría el cliente web)."""

import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pytest

RAIZ = Path(__file__).resolve().parent.parent
SERVICIOS = ["auth", "salas", "reservas", "notificaciones", "gateway"]


def _puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def api(tmp_path_factory):
    puertos = {s: _puerto_libre() for s in SERVICIOS}
    env = os.environ.copy()
    env.update({
        "DATA_DIR": str(tmp_path_factory.mktemp("datos")),
        "JWT_SECRET": "clave-de-tests-de-integracion-0123456789-abcdef",
        "INTERNAL_API_KEY": "clave-interna-tests",
        "PYTHONPATH": str(RAIZ),
        **{f"{s.upper()}_URL": f"http://127.0.0.1:{puertos[s]}" for s in SERVICIOS if s != "gateway"},
    })
    env.pop("SMTP_HOST", None)
    procesos = [
        subprocess.Popen(
            [sys.executable, "-m", "uvicorn", f"servicios.{s}.main:app", "--port", str(puertos[s]),
             "--log-level", "warning"],
            cwd=RAIZ, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        for s in SERVICIOS
    ]
    cliente = httpx.Client(base_url=f"http://127.0.0.1:{puertos['gateway']}", timeout=10)
    limite = time.time() + 30
    while time.time() < limite:
        try:
            if cliente.get("/salud/servicios").status_code == 200:
                break
        except httpx.HTTPError:
            pass
        time.sleep(0.3)
    else:
        pytest.fail("Los microservicios no han arrancado")
    yield cliente
    cliente.close()
    for p in procesos:
        p.terminate()
    for p in procesos:
        p.wait(timeout=10)


def _token(api, email, password) -> dict:
    r = api.post("/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _manana(hora: int, minuto: int = 0) -> str:
    d = (datetime.now() + timedelta(days=1)).replace(hour=hora, minute=minuto, second=0, microsecond=0)
    return d.isoformat(timespec="minutes")


@pytest.fixture(scope="module")
def ana(api):
    return _token(api, "ana@empresa.com", "Empleado123")


@pytest.fixture(scope="module")
def admin(api):
    return _token(api, "admin@reservasala.com", "Admin1234")


def test_rutas_protegidas_sin_token(api):
    assert api.get("/salas").status_code == 401
    assert api.get("/reservas/mias", headers={"Authorization": "Bearer abc.def.ghi"}).status_code == 401


def test_rutas_internas_bloqueadas(api, ana):
    assert api.get("/internal/salas", headers=ana).status_code == 404
    assert api.post("/internal/verificar", json={"token": "x"}).status_code == 404


def test_registro_y_login(api):
    datos = {"nombre": "Luis Martín", "email": "luis@empresa.com", "password": "Empleado123"}
    r = api.post("/auth/registro", json=datos)
    assert r.status_code == 201 and r.json()["rol"] == "EMPLEADO"
    assert api.post("/auth/registro", json=datos).status_code == 409
    assert api.post("/auth/login", json={"email": "luis@empresa.com", "password": "mala12345"}).status_code == 401
    sesion = api.post("/auth/login", json={"email": "luis@empresa.com", "password": "Empleado123"}).json()
    assert sesion["token_type"] == "bearer" and sesion["rol"] == "EMPLEADO"
    assert 1700 < sesion["expira_en_segundos"] <= 1800  # 30 minutos


def test_control_de_acceso_por_rol(api, ana, admin):
    assert api.get("/usuarios", headers=ana).status_code == 403
    assert api.post("/edificios", headers=ana, json={"nombre": "Pirata"}).status_code == 403
    assert api.get("/usuarios", headers=admin).status_code == 200
    # El administrador no es un Empleado: no puede reservar
    r = api.post("/reservas", headers=admin, json={"id_sala": 1, "inicio": _manana(8), "fin": _manana(9)})
    assert r.status_code == 403


def test_flujo_completo_de_reserva(api, ana):
    filtro = {"inicio": _manana(16), "fin": _manana(17), "capacidad": 10, "equipamiento": "Videoconferencia"}
    libres = api.get("/salas/disponibles", headers=ana, params=filtro).json()
    assert libres and all(s["capacidad"] >= 10 for s in libres)
    assert all(any(e["nombre"] == "Videoconferencia" for e in s["equipamiento"]) for s in libres)
    sala = libres[0]

    r = api.post("/reservas", headers=ana, json={"id_sala": sala["id"], "inicio": _manana(16), "fin": _manana(17),
                                                 "motivo": "Demo", "num_asistentes": 3})
    assert r.status_code == 201
    reserva = r.json()
    assert reserva["estado"] == "CONFIRMADA"

    # RF05: solapamiento -> 409 y la sala deja de aparecer como libre
    solapada = {"id_sala": sala["id"], "inicio": _manana(16, 30), "fin": _manana(18)}
    assert api.post("/reservas", headers=ana, json=solapada).status_code == 409
    ids_libres = {s["id"] for s in api.get("/salas/disponibles", headers=ana, params=filtro).json()}
    assert sala["id"] not in ids_libres

    # RF05: capacidad
    r = api.post("/reservas", headers=ana, json={"id_sala": sala["id"], "inicio": _manana(19), "fin": _manana(20),
                                                 "num_asistentes": sala["capacidad"] + 1})
    assert r.status_code == 422

    # RF06 / RF07
    assert any(x["id"] == reserva["id"] for x in api.get("/reservas/mias", headers=ana).json())
    r = api.put(f"/reservas/{reserva['id']}", headers=ana, json={"inicio": _manana(18), "fin": _manana(19)})
    assert r.status_code == 200 and r.json()["inicio"].startswith(_manana(18))

    # RF08 (+ 403 si no es tuya)
    otro = api.post("/auth/registro", json={"nombre": "Eva", "email": "eva@empresa.com", "password": "Empleado123"})
    assert otro.status_code == 201
    eva = _token(api, "eva@empresa.com", "Empleado123")
    assert api.delete(f"/reservas/{reserva['id']}", headers=eva).status_code == 403
    r = api.delete(f"/reservas/{reserva['id']}", headers=ana)
    assert r.status_code == 200 and r.json()["estado"] == "CANCELADA"
    assert api.delete(f"/reservas/{reserva['id']}", headers=ana).status_code == 409

    # RF09: confirmación, modificación y cancelación notificadas
    asuntos = [n["asunto"] for n in api.get("/notificaciones/mias", headers=ana).json()]
    for asunto in ("Reserva confirmada", "Reserva modificada", "Reserva cancelada"):
        assert asunto in asuntos


def test_reservas_validaciones(api, ana):
    assert api.post("/reservas", headers=ana, json={"id_sala": 1, "inicio": "2020-01-01T10:00",
                                                    "fin": "2020-01-01T11:00"}).status_code == 422
    assert api.post("/reservas", headers=ana, json={"id_sala": 1, "inicio": _manana(11),
                                                    "fin": _manana(10)}).status_code == 422
    assert api.post("/reservas", headers=ana, json={"id_sala": 9999, "inicio": _manana(10),
                                                    "fin": _manana(11)}).status_code == 404


def test_admin_gestiona_salas(api, ana, admin):
    edificio = api.post("/edificios", headers=admin, json={"nombre": "Edificio Test", "direccion": "Calle 1"}).json()
    sala = api.post("/salas", headers=admin, json={"id_edificio": edificio["id"], "nombre": "Sala Test",
                                                   "capacidad": 5, "equipamiento_ids": [1]})
    assert sala.status_code == 201
    sala = sala.json()
    assert api.post("/salas", headers=admin, json={"id_edificio": edificio["id"], "nombre": "Sala Test",
                                                   "capacidad": 5}).status_code == 422  # nombre repetido
    r = api.post("/reservas", headers=ana, json={"id_sala": sala["id"], "inicio": _manana(12), "fin": _manana(13)})
    assert r.status_code == 201
    # Deshabilitada: no se puede reservar
    api.patch(f"/salas/{sala['id']}/habilitada", headers=admin, json={"habilitada": False})
    r = api.post("/reservas", headers=ana, json={"id_sala": sala["id"], "inicio": _manana(14), "fin": _manana(15)})
    assert r.status_code == 409
    # Composición: borrar el edificio borra la sala y cancela sus reservas futuras
    borrado = api.delete(f"/edificios/{edificio['id']}", headers=admin).json()
    assert borrado["reservas_canceladas"] == 1
    assert api.get(f"/salas/{sala['id']}", headers=admin).status_code == 404


def test_desactivar_cuenta_invalida_el_token(api, admin):
    api.post("/auth/registro", json={"nombre": "Temporal", "email": "temp@empresa.com", "password": "Empleado123"})
    temporal = _token(api, "temp@empresa.com", "Empleado123")
    yo = api.get("/auth/yo", headers=temporal).json()
    assert api.patch(f"/usuarios/{yo['id']}/activo", headers=admin, json={"activo": False}).status_code == 200
    assert api.get("/reservas/mias", headers=temporal).status_code == 403
    assert api.post("/auth/login", json={"email": "temp@empresa.com", "password": "Empleado123"}).status_code == 403


def test_estadisticas(api, ana, admin):
    api.post("/reservas", headers=ana, json={"id_sala": 2, "inicio": _manana(9), "fin": _manana(11), "num_asistentes": 2})
    stats = api.get("/estadisticas", headers=admin)
    assert stats.status_code == 200
    datos = stats.json()
    assert datos["total_reservas"] >= 1 and datos["por_franja"]["09:00"] >= 1
    assert api.get("/estadisticas", headers=ana).status_code == 403


def test_documentacion_unificada(api):
    especificacion = api.get("/openapi.json").json()
    assert "/reservas" in especificacion["paths"] and "/auth/login" in especificacion["paths"]
    assert not any(p.startswith("/internal") for p in especificacion["paths"])


def test_un_empleado_no_reserva_dos_salas_a_la_vez(api, ana):
    r1 = api.post("/reservas", headers=ana, json={"id_sala": 1, "inicio": _manana(7), "fin": _manana(8)})
    assert r1.status_code == 201
    r2 = api.post("/reservas", headers=ana, json={"id_sala": 3, "inicio": _manana(7, 30), "fin": _manana(8, 30)})
    assert r2.status_code == 409 and "Ya tienes otra reserva" in r2.json()["detail"]
    # Tampoco se puede mover otra reserva propia a ese horario
    r3 = api.post("/reservas", headers=ana, json={"id_sala": 3, "inicio": _manana(8), "fin": _manana(9)})
    assert r3.status_code == 201
    r4 = api.put(f"/reservas/{r3.json()['id']}", headers=ana, json={"inicio": _manana(7, 30), "fin": _manana(8, 30)})
    assert r4.status_code == 409
    for r in (r1, r3):
        assert api.delete(f"/reservas/{r.json()['id']}", headers=ana).status_code == 200


def test_renombrar_edificio_con_nombre_repetido(api, admin):
    edificio = api.post("/edificios", headers=admin, json={"nombre": "Edificio Provisional"}).json()
    for repetido in ("Sede Central", "SEDE CENTRAL", "edificio norte"):
        r = api.put(f"/edificios/{edificio['id']}", headers=admin, json={"nombre": repetido})
        assert r.status_code == 422, (repetido, r.text)
    assert api.put(f"/edificios/{edificio['id']}", headers=admin, json={"nombre": "Edificio Sur"}).status_code == 200
    assert api.delete(f"/edificios/{edificio['id']}", headers=admin).status_code == 200
