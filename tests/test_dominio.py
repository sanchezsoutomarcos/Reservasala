"""Tests unitarios de la capa de dominio (clases del diagrama de clases)."""

from datetime import datetime, timedelta

import pytest

from reservasala.dominio import (
    Administrador,
    CapacidadExcedidaError,
    CredencialesInvalidasError,
    DatosInvalidosError,
    Edificio,
    Empleado,
    Equipamiento,
    EstadoReserva,
    INotificador,
    Notificacion,
    NotificadorEmail,
    OperacionNoPermitidaError,
    Reserva,
    Rol,
    Sala,
    SalaNoDisponibleError,
    ServicioAutenticacion,
    TokenInvalidoError,
    Usuario,
    UsuarioInactivoError,
)

CLAVE = "clave-de-pruebas-con-mas-de-32-caracteres-123"
MANANA = (datetime.now() + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)


@pytest.fixture
def sala() -> Sala:
    s = Sala(1, "Sala Hermes", 8, planta=1)
    s.agregar_equipamiento(Equipamiento(1, "Proyector"))
    return s


@pytest.fixture
def empleado() -> Empleado:
    e = Empleado(1, "Ana García", "ana@empresa.com", departamento="Marketing")
    e.establecer_password("Empleado123")
    return e


# --------------------------- Usuarios y herencia ---------------------------- #
def test_usuario_es_abstracto():
    with pytest.raises(TypeError):
        Usuario(1, "X", "x@x.com")  # no se puede instanciar una clase abstracta


def test_roles_por_herencia(empleado):
    assert empleado.obtener_rol() == Rol.EMPLEADO
    assert Administrador(2, "Admin", "admin@x.com").obtener_rol() == Rol.ADMINISTRADOR


def test_password_se_guarda_con_bcrypt(empleado):
    assert empleado.password_hash.startswith("$2b$")
    assert "Empleado123" not in empleado.password_hash
    assert empleado.comprobar_password("Empleado123")
    assert not empleado.comprobar_password("otra")


def test_politica_de_password():
    with pytest.raises(DatosInvalidosError):
        Usuario.hashear_password("corta1")
    with pytest.raises(DatosInvalidosError):
        Usuario.hashear_password("sinnumeros")


def test_email_invalido():
    with pytest.raises(DatosInvalidosError):
        Empleado(1, "Ana", "no-es-un-email")


def test_cambiar_password(empleado):
    assert not empleado.cambiar_password("mala", "Nueva12345")
    assert empleado.cambiar_password("Empleado123", "Nueva12345")
    assert empleado.comprobar_password("Nueva12345")


# ------------------------------- JWT / Token -------------------------------- #
def test_login_devuelve_token_valido(empleado):
    auth = ServicioAutenticacion(CLAVE, minutos_expiracion=30)
    token = empleado.iniciar_sesion("Empleado123", auth)
    assert not token.esta_expirado()
    datos = auth.verificar_token(token.valor)
    assert datos["id_usuario"] == 1 and datos["rol"] == "EMPLEADO"


def test_login_incorrecto_y_cuenta_inactiva(empleado):
    auth = ServicioAutenticacion(CLAVE)
    with pytest.raises(CredencialesInvalidasError):
        empleado.iniciar_sesion("incorrecta", auth)
    empleado.desactivar()
    with pytest.raises(UsuarioInactivoError):
        empleado.iniciar_sesion("Empleado123", auth)


def test_token_caducado_y_manipulado(empleado):
    caduca_ya = ServicioAutenticacion(CLAVE, minutos_expiracion=-1)
    token = caduca_ya.generar_token(empleado)
    assert token.esta_expirado()
    with pytest.raises(TokenInvalidoError):
        caduca_ya.verificar_token(token.valor)
    auth = ServicioAutenticacion(CLAVE)
    bueno = auth.generar_token(empleado).valor
    with pytest.raises(TokenInvalidoError):
        auth.verificar_token(bueno[:-3] + "abc")  # firma alterada
    with pytest.raises(TokenInvalidoError):
        ServicioAutenticacion("otra-clave-distinta-de-mas-de-32-caracteres!").verificar_token(bueno)


def test_clave_jwt_demasiado_corta():
    with pytest.raises(ValueError):
        ServicioAutenticacion("corta")


# ------------------------- Edificio, Sala, Equipamiento -------------------- #
def test_composicion_edificio_salas():
    edificio = Edificio(1, "Sede Central")
    admin = Administrador(9, "Admin", "admin@x.com")
    sala = admin.crear_sala(edificio, {"id": 5, "nombre": "Sala Olimpo", "capacidad": 20})
    assert sala.id_edificio == 1 and edificio.listar_salas() == [sala]
    with pytest.raises(DatosInvalidosError):
        admin.crear_sala(edificio, {"nombre": "sala olimpo", "capacidad": 4})  # nombre repetido
    assert admin.eliminar_sala(edificio, 5)
    assert edificio.listar_salas() == []


def test_agregacion_equipamiento(sala):
    proyector = sala.equipamiento[0]
    otra = Sala(2, "Sala Olimpo", 20)
    otra.agregar_equipamiento(proyector)  # el mismo equipamiento puede estar en varias salas
    assert sala.tiene_equipamiento(["proyector"]) and otra.tiene_equipamiento(["Proyector"])
    assert not sala.tiene_equipamiento(["Pizarra"])


def test_capacidad_invalida():
    with pytest.raises(DatosInvalidosError):
        Sala(1, "Sala", 0)


# ---------------------------------- Reservas -------------------------------- #
def test_crear_reserva_y_estados(sala, empleado):
    reserva = empleado.crear_reserva(sala, MANANA, MANANA + timedelta(hours=1), "Reunión", 5)
    assert reserva.estado == EstadoReserva.PENDIENTE
    reserva.confirmar()
    assert reserva.estado == EstadoReserva.CONFIRMADA
    assert empleado.consultar_reservas() == [reserva]
    assert reserva in sala.reservas


def test_solapamiento(sala, empleado):
    empleado.crear_reserva(sala, MANANA, MANANA + timedelta(hours=1))
    with pytest.raises(SalaNoDisponibleError):
        empleado.crear_reserva(sala, MANANA + timedelta(minutes=30), MANANA + timedelta(hours=2))
    # Reservas consecutivas (fin == inicio) no se solapan
    empleado.crear_reserva(sala, MANANA + timedelta(hours=1), MANANA + timedelta(hours=2))


@pytest.mark.parametrize(
    ("ini", "fin", "esperado"),
    [(9, 10, False), (9, 11, True), (10, 11, True), (10.5, 10.75, True), (11, 12, False), (9.5, 12, True)],
)
def test_solapa_con(ini, fin, esperado):
    base = MANANA.replace(hour=0)
    reserva = Reserva(1, 1, 1, base + timedelta(hours=10), base + timedelta(hours=11))
    assert reserva.solapa_con(base + timedelta(hours=ini), base + timedelta(hours=fin)) is esperado


def test_capacidad_excedida(sala, empleado):
    with pytest.raises(CapacidadExcedidaError):
        empleado.crear_reserva(sala, MANANA, MANANA + timedelta(hours=1), num_asistentes=9)


def test_sala_deshabilitada(sala, empleado):
    sala.deshabilitar()
    assert not sala.esta_disponible(MANANA, MANANA + timedelta(hours=1))
    with pytest.raises(SalaNoDisponibleError):
        empleado.crear_reserva(sala, MANANA, MANANA + timedelta(hours=1))


def test_no_se_reserva_en_el_pasado(sala, empleado):
    with pytest.raises(DatosInvalidosError):
        empleado.crear_reserva(sala, MANANA - timedelta(days=3), MANANA - timedelta(days=3, hours=-1),
                               ahora=datetime.now())


def test_horario_invalido():
    with pytest.raises(DatosInvalidosError):
        Reserva(None, 1, 1, MANANA, MANANA)  # fin == inicio


def test_cancelar_reserva(sala, empleado):
    reserva = empleado.crear_reserva(sala, MANANA, MANANA + timedelta(hours=1))
    reserva.id = 7
    reserva.confirmar()
    assert empleado.cancelar_reserva(7, ahora=datetime.now())
    assert reserva.estado == EstadoReserva.CANCELADA
    assert sala.esta_disponible(MANANA, MANANA + timedelta(hours=1))  # la sala queda libre
    assert not empleado.cancelar_reserva(99)  # no es suya
    with pytest.raises(OperacionNoPermitidaError):
        reserva.cancelar()  # ya cancelada


def test_no_cancelar_si_ya_empezo(sala, empleado):
    reserva = empleado.crear_reserva(sala, MANANA, MANANA + timedelta(hours=1))
    reserva.id = 1
    with pytest.raises(OperacionNoPermitidaError):
        empleado.cancelar_reserva(1, ahora=MANANA + timedelta(minutes=5))


def test_modificar_y_finalizar(sala, empleado):
    reserva = empleado.crear_reserva(sala, MANANA, MANANA + timedelta(hours=1))
    reserva.id = 1
    reserva.confirmar()
    assert sala.esta_disponible(MANANA + timedelta(minutes=30), MANANA + timedelta(hours=2), excluir_reserva=1)
    reserva.modificar(MANANA + timedelta(minutes=30), MANANA + timedelta(hours=2))
    assert reserva.duracion_horas() == 1.5
    assert reserva.finalizar_si_procede(MANANA + timedelta(hours=3))
    assert reserva.estado == EstadoReserva.FINALIZADA


# ------------------------------- Administración ----------------------------- #
def test_gestionar_usuario(empleado):
    admin = Administrador(2, "Admin", "admin@x.com")
    admin.gestionar_usuario(empleado, activo=False)
    assert not empleado.activo
    with pytest.raises(DatosInvalidosError):
        admin.gestionar_usuario(admin, activo=False)  # no puede desactivarse a sí mismo


def test_estadisticas(sala, empleado):
    r1 = empleado.crear_reserva(sala, MANANA, MANANA + timedelta(hours=2), num_asistentes=4)
    r1.confirmar()
    r2 = empleado.crear_reserva(sala, MANANA + timedelta(hours=3), MANANA + timedelta(hours=4), num_asistentes=2)
    r2.cancelar()
    stats = Administrador(2, "Admin", "admin@x.com").ver_estadisticas([sala, Sala(2, "Vacía", 4)])
    assert stats["total_reservas"] == 1 and stats["total_canceladas"] == 1
    assert stats["horas_reservadas"] == 2
    assert stats["sala_mas_usada"] == "Sala Hermes"
    assert stats["por_franja"]["10:00"] == 1 and stats["por_franja"]["11:00"] == 1
    assert stats["por_franja"]["12:00"] == 0


# ------------------------------- Notificaciones ----------------------------- #
def test_notificador_implementa_interfaz():
    notificador = NotificadorEmail()  # sin SMTP: modo simulado
    assert isinstance(notificador, INotificador)
    n = Notificacion(None, "ana@empresa.com", "Reserva confirmada", "Hola")
    assert notificador.enviar(n) and n.esta_enviada()


def test_notificador_smtp_caido_no_rompe():
    n = Notificacion(None, "ana@empresa.com", "Asunto", "Texto")
    assert NotificadorEmail("127.0.0.1", puerto=1, timeout=0.5).enviar(n) is False
    assert not n.esta_enviada()


def test_un_empleado_no_puede_estar_en_dos_salas_a_la_vez(sala, empleado):
    otra = Sala(2, "Sala Olimpo", 20)
    empleado.crear_reserva(sala, MANANA, MANANA + timedelta(hours=1))
    with pytest.raises(OperacionNoPermitidaError, match="Ya tienes otra reserva"):
        empleado.crear_reserva(otra, MANANA + timedelta(minutes=30), MANANA + timedelta(hours=2))
    assert otra.reservas == []  # la otra sala no queda bloqueada
    empleado.crear_reserva(otra, MANANA + timedelta(hours=1), MANANA + timedelta(hours=2))  # justo después, sí
