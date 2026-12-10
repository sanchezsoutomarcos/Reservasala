"""
Cliente de demostración de ReservaSala (como el cliente con requests de la Práctica 2).

Recorre los casos de uso principales contra el API Gateway y muestra cada
petición y su respuesta. Con los servicios en marcha:

    python cliente.py                      # usa http://localhost:8000
    python cliente.py http://otra-url:8000
"""

import sys
import uuid
from datetime import datetime, timedelta

import requests

URL = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
VERDE, ROJO, GRIS, NEGRITA, FIN = "\033[32m", "\033[31m", "\033[90m", "\033[1m", "\033[0m"
errores = 0


def paso(texto: str) -> None:
    print(f"\n{NEGRITA}▶ {texto}{FIN}")


def llamar(metodo: str, ruta: str, esperado: int, token: str | None = None, **kwargs):
    global errores
    cabeceras = {"Authorization": f"Bearer {token}"} if token else {}
    r = requests.request(metodo, URL + ruta, headers=cabeceras, timeout=10, **kwargs)
    ok = r.status_code == esperado
    errores += 0 if ok else 1
    color = VERDE if ok else ROJO
    print(f"  {metodo:<6} {ruta:<48} {color}{r.status_code}{FIN} {GRIS}(esperado {esperado}){FIN}")
    try:
        datos = r.json()
    except ValueError:
        datos = None
    if isinstance(datos, dict) and "detail" in datos and r.status_code >= 400:
        print(f"         {GRIS}→ {datos['detail']}{FIN}")
    return datos


def manana_a(hora: int, minuto: int = 0) -> str:
    dia = (datetime.now() + timedelta(days=1)).replace(hour=hora, minute=minuto, second=0, microsecond=0)
    return dia.isoformat(timespec="minutes")


def main() -> int:
    print(f"{NEGRITA}ReservaSala · demo contra {URL}{FIN}")

    paso("Seguridad: sin token no se puede acceder (RNF01)")
    llamar("GET", "/salas", 401)
    llamar("GET", "/salas", 401, token="token.falso.123")

    paso("RF01 · Registro de un empleado nuevo y RF02 · inicio de sesión")
    email = f"empleado.{uuid.uuid4().hex[:6]}@empresa.com"
    llamar("POST", "/auth/registro", 201,
           json={"nombre": "Carlos Pérez", "email": email, "password": "Empleado123", "departamento": "Ventas"})
    llamar("POST", "/auth/registro", 409,
           json={"nombre": "Carlos Pérez", "email": email, "password": "Empleado123"})
    llamar("POST", "/auth/login", 401, json={"email": email, "password": "incorrecta1"})
    sesion = llamar("POST", "/auth/login", 200, json={"email": email, "password": "Empleado123"})
    token = sesion["access_token"]
    print(f"  Token JWT ({sesion['rol']}, caduca en {sesion['expira_en_segundos'] // 60} min): {token[:40]}...")
    yo = llamar("GET", "/auth/yo", 200, token=token)

    paso("RF03 · Consultar salas disponibles mañana de 10:00 a 11:00 (≥ 6 personas, con proyector)")
    filtro = {"inicio": manana_a(10), "fin": manana_a(11), "capacidad": 6, "equipamiento": "Proyector"}
    libres = llamar("GET", "/salas/disponibles", 200, token=token, params=filtro)
    for s in libres:
        print(f"   · {s['nombre']} ({s['nombre_edificio']}) - {s['capacidad']} pers. - "
              + ", ".join(e["nombre"] for e in s["equipamiento"]))
    sala = libres[0]

    paso(f"RF04 · Reservar '{sala['nombre']}' y RF05 · reglas de negocio")
    reserva = llamar("POST", "/reservas", 201, token=token, json={
        "id_sala": sala["id"], "inicio": manana_a(10), "fin": manana_a(11),
        "motivo": "Reunión con cliente", "num_asistentes": 6})
    print(f"   Reserva #{reserva['id']} en estado {reserva['estado']}")
    llamar("POST", "/reservas", 409, token=token, json={  # se solapa
        "id_sala": sala["id"], "inicio": manana_a(10, 30), "fin": manana_a(12), "num_asistentes": 2})
    llamar("POST", "/reservas", 422, token=token, json={  # supera la capacidad
        "id_sala": sala["id"], "inicio": manana_a(15), "fin": manana_a(16), "num_asistentes": 99})
    llamar("POST", "/reservas", 422, token=token, json={  # en el pasado
        "id_sala": sala["id"], "inicio": "2020-01-01T10:00", "fin": "2020-01-01T11:00"})
    libres_despues = llamar("GET", "/salas/disponibles", 200, token=token, params=filtro)
    print(f"   '{sala['nombre']}' ya no aparece como libre: {all(s['id'] != sala['id'] for s in libres_despues)}")

    paso("RF06 · Mis reservas y RF07 · modificar el horario")
    llamar("GET", "/reservas/mias", 200, token=token)
    modificada = llamar("PUT", f"/reservas/{reserva['id']}", 200, token=token,
                        json={"inicio": manana_a(12), "fin": manana_a(13)})
    print(f"   Nuevo horario: {modificada['inicio']} → {modificada['fin']}")

    paso("Seguridad: control de acceso por rol (RNF03) y propiedad de las reservas")
    llamar("GET", "/usuarios", 403, token=token)
    llamar("POST", "/salas", 403, token=token, json={"id_edificio": 1, "nombre": "Sala Pirata", "capacidad": 3})
    ana = llamar("POST", "/auth/login", 200, json={"email": "ana@empresa.com", "password": "Empleado123"})
    llamar("DELETE", f"/reservas/{reserva['id']}", 403, token=ana["access_token"])  # no es suya
    llamar("GET", "/internal/salas", 404, token=token)  # rutas internas bloqueadas en el gateway

    paso("RF08 · Cancelar la reserva y RF09 · notificaciones por correo")
    cancelada = llamar("DELETE", f"/reservas/{reserva['id']}", 200, token=token)
    print(f"   Estado: {cancelada['estado']}")
    llamar("DELETE", f"/reservas/{reserva['id']}", 409, token=token)
    correos = llamar("GET", "/notificaciones/mias", 200, token=token)
    for c in correos:
        print(f"   ✉ {c['asunto']} → {c['destinatario']} [{c['canal']}]")

    paso("Administrador: RF10 salas, RF11 usuarios y RF12 estadísticas")
    admin = llamar("POST", "/auth/login", 200,
                   json={"email": "admin@reservasala.com", "password": "Admin1234"})["access_token"]
    nueva = llamar("POST", "/salas", 201, token=admin, json={
        "id_edificio": 1, "nombre": f"Sala Demo {uuid.uuid4().hex[:4]}", "capacidad": 6, "planta": 3,
        "equipamiento_ids": [1]})
    llamar("PATCH", f"/salas/{nueva['id']}/habilitada", 200, token=admin, json={"habilitada": False})
    llamar("POST", "/reservas", 409, token=token, json={  # sala deshabilitada
        "id_sala": nueva["id"], "inicio": manana_a(9), "fin": manana_a(10), "num_asistentes": 2})
    llamar("DELETE", f"/salas/{nueva['id']}", 200, token=admin)
    llamar("PATCH", f"/usuarios/{yo['id']}/activo", 200, token=admin, json={"activo": False})
    llamar("GET", "/reservas/mias", 403, token=token)  # cuenta desactivada: el token deja de valer
    llamar("PATCH", f"/usuarios/{yo['id']}/activo", 200, token=admin, json={"activo": True})
    libres_9 = llamar("GET", "/salas/disponibles", 200, token=token,
                      params={"inicio": manana_a(9), "fin": manana_a(11), "capacidad": 4})
    if libres_9:  # una reserva que se queda, para que las estadísticas tengan datos
        llamar("POST", "/reservas", 201, token=token, json={"id_sala": libres_9[0]["id"], "inicio": manana_a(9),
               "fin": manana_a(11), "motivo": "Planificación", "num_asistentes": 4})
    stats = llamar("GET", "/estadisticas", 200, token=admin)
    print(f"   Reservas: {stats['total_reservas']} · canceladas: {stats['total_canceladas']} · "
          f"sala más usada: {stats['sala_mas_usada']} · franja más demandada: {stats['franja_mas_demandada']}")

    print(f"\n{NEGRITA}{'✓ Todo correcto' if not errores else f'✗ {errores} comprobaciones fallidas'}{FIN}")
    return 1 if errores else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except requests.ConnectionError:
        print(f"{ROJO}No se puede conectar con {URL}. ¿Están los servicios en marcha?{FIN}")
        print("  docker compose up --build    o    python run_local.py")
        sys.exit(2)
