"""
ReservaSala - Demostración por consola de la capa de dominio (Práctica 1).

Ejecuta un caso de uso completo usando solo las clases del diagrama de clases,
sin API ni base de datos:

    python main.py

La aplicación real (microservicios + API REST + JWT + Docker) se arranca con:

    docker compose up --build        (o, sin Docker:  python run_local.py)
"""

import logging
from datetime import timedelta

from reservasala.config import config
from reservasala.dominio import (
    Administrador,
    CapacidadExcedidaError,
    CredencialesInvalidasError,
    Edificio,
    Empleado,
    Equipamiento,
    Notificacion,
    NotificadorEmail,
    SalaNoDisponibleError,
    ServicioAutenticacion,
)
from reservasala.tiempo import ahora, formato_humano


def titulo(texto: str) -> None:
    print(f"\n{'=' * 64}\n  {texto}\n{'=' * 64}")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="    %(message)s")

    titulo("1. Edificios, salas y equipamiento (composición y agregación)")
    admin = Administrador(1, "Laura Admin", "admin@empresa.com", nivel_acceso=2)
    admin.establecer_password("Admin1234")

    sede = Edificio(1, "Sede Central", "Calle Gran Vía 1, Madrid")
    proyector = Equipamiento(1, "Proyector", "audiovisual")
    pizarra = Equipamiento(2, "Pizarra", "mobiliario")
    video = Equipamiento(3, "Videoconferencia", "audiovisual")

    hermes = admin.crear_sala(sede, {"id": 1, "nombre": "Sala Hermes", "capacidad": 8, "planta": 1})
    olimpo = admin.crear_sala(sede, {"id": 2, "nombre": "Sala Olimpo", "capacidad": 20, "planta": 2})
    hermes.agregar_equipamiento(proyector)
    hermes.agregar_equipamiento(pizarra)
    olimpo.agregar_equipamiento(proyector)
    olimpo.agregar_equipamiento(video)
    print(f"  {sede}")
    for sala in sede.listar_salas():
        equipos = ", ".join(e.nombre for e in sala.equipamiento)
        print(f"   - {sala.nombre}: {sala.capacidad} personas, planta {sala.planta} [{equipos}]")

    titulo("2. Usuarios (herencia) e inicio de sesión con JWT")
    auth = ServicioAutenticacion(config.JWT_SECRET, minutos_expiracion=30)
    ana = Empleado(2, "Ana García", "ana@empresa.com", departamento="Marketing")
    ana.establecer_password("Empleado123")
    print(f"  {ana} -> rol {ana.obtener_rol().value}")
    print(f"  {admin} -> rol {admin.obtener_rol().value}")
    print(f"  Hash bcrypt de la contraseña de Ana: {ana.password_hash[:29]}...")

    try:
        ana.iniciar_sesion("contraseña-mala", auth)
    except CredencialesInvalidasError as error:
        print(f"  Login con contraseña incorrecta -> {error}")

    token = ana.iniciar_sesion("Empleado123", auth)
    print(f"  Login correcto -> {token}")
    print(f"  ¿Token expirado? {token.esta_expirado()}  (caduca en {token.segundos_restantes() // 60} min)")
    print(f"  Datos dentro del token: {auth.verificar_token(token.valor)}")

    titulo("3. Reservas (RF04, RF05) con control de solapamientos")
    manana = (ahora() + timedelta(days=1)).replace(hour=10, minute=0)
    notificador = NotificadorEmail()  # sin servidor SMTP -> modo simulado

    reserva = ana.crear_reserva(hermes, manana, manana + timedelta(hours=1), "Reunión de campaña", 5, ahora())
    reserva.id = 1  # en la API el id lo asigna la base de datos
    reserva.confirmar()
    print(f"  Reserva creada: {reserva}")
    notificador.enviar(Notificacion(None, ana.email, "Reserva confirmada",
                                    f"{reserva.nombre_sala} el {formato_humano(reserva.inicio)}"))

    try:
        ana.crear_reserva(hermes, manana + timedelta(minutes=30), manana + timedelta(hours=2), "Solapada", 2)
    except SalaNoDisponibleError as error:
        print(f"  Reserva solapada rechazada -> {error}")

    try:
        ana.crear_reserva(olimpo, manana, manana + timedelta(hours=1), "Demasiada gente", 35)
    except CapacidadExcedidaError as error:
        print(f"  Capacidad superada -> {error}")

    disponible = hermes.esta_disponible(manana + timedelta(hours=1), manana + timedelta(hours=2))
    print(f"  ¿Sala Hermes libre de 11:00 a 12:00? {disponible}")

    titulo("4. Modificar (RF07) y cancelar (RF08)")
    nuevo_inicio = manana + timedelta(hours=2)
    if hermes.esta_disponible(nuevo_inicio, nuevo_inicio + timedelta(hours=1), excluir_reserva=reserva.id):
        reserva.modificar(nuevo_inicio, nuevo_inicio + timedelta(hours=1))
    print(f"  Reserva modificada: {reserva}")
    segunda = ana.crear_reserva(olimpo, manana, manana + timedelta(hours=2), "Formación", 12, ahora())
    segunda.confirmar()
    segunda.id = 2
    print(f"  Segunda reserva: {segunda}")
    print(f"  Cancelada: {ana.cancelar_reserva(2, ahora())} -> {segunda}")
    print("  Mis reservas:")
    for r in ana.consultar_reservas():
        print(f"   - {r.nombre_sala}: {formato_humano(r.inicio)} ({r.estado.value})")

    titulo("5. Administración (RF11, RF12)")
    admin.gestionar_usuario(ana, activo=False)
    print(f"  Ana desactivada por el administrador -> activa = {ana.activo}")
    admin.gestionar_usuario(ana, activo=True)
    estadisticas = admin.ver_estadisticas(sede.listar_salas())
    print(f"  Reservas: {estadisticas['total_reservas']} | canceladas: {estadisticas['total_canceladas']}"
          f" | sala más usada: {estadisticas['sala_mas_usada']}"
          f" | franja más demandada: {estadisticas['franja_mas_demandada']}")
    print("\nDemostración terminada. Para la API completa: docker compose up --build\n")


if __name__ == "__main__":
    main()
