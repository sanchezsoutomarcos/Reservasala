# ReservaSala

**Sistema de gestión de reservas de salas de reuniones para empresas.**

Proyecto final de *Arquitectura del Software* (UIE, curso 2026-27).

**Equipo:** Marcos Sánchez, Jacobo Louro, Sergio Domínguez y Gonzalo Tomé.

En muchas empresas las salas se reservan con hojas de cálculo compartidas o por correo, o directamente se ocupan sin avisar. Eso provoca reservas duplicadas, salas bloqueadas que nadie usa y ningún dato sobre cómo se aprovecha la oficina. ReservaSala centraliza las reservas:

- Los **empleados** ven en tiempo real qué salas están libres, con qué aforo y equipamiento, y las reservan en segundos.
- El sistema **impide las reservas solapadas** y **avisa por correo** al confirmar, modificar o cancelar.
- Los **administradores** gestionan edificios, salas y usuarios, y consultan **estadísticas de ocupación**.

---

## Qué pide el enunciado y dónde está

| Objetivo del enunciado | Implementación |
|---|---|
| **1. Clases y métodos del problema con POO** (Práctica 1) | `reservasala/dominio/`: las clases del diagrama de la Entrega 1, más `main.py` como demo por consola. |
| **2. API REST con microservicios** (Práctica 2) | `servicios/`: 4 microservicios FastAPI y un **API Gateway**. Cada uno tiene su `main.py` (API), su `service.py` (lógica) y su `repositorio.py` (base de datos propia). |
| **3. Ciberseguridad con JWT** (Práctica 4) | Tokens **JWT** que caducan a los 30 min, contraseñas con **bcrypt**, control de acceso **por rol** y endpoints internos protegidos (ver [Seguridad](#seguridad)). |
| **4. Contenerización con Docker** (Práctica 3) | `Dockerfile` y `docker-compose.yml`: **un contenedor por microservicio**, todo se levanta con un único comando. El mismo `Dockerfile` también funciona solo (`docker build` + `docker run`), como en la Práctica 3. |
| Entregables | Proyecto Python, `requirements.txt`, `Dockerfile` y la presentación (`docs/ReservaSala_Presentacion.pdf`). |

---

## Puesta en marcha

### Opción A · Docker (recomendada)

```bash
docker compose up --build
```

| URL | Qué es |
|---|---|
| http://localhost:8000 | **Cliente web** de ReservaSala |
| http://localhost:8000/docs | **Swagger** con la API completa (unificada en el gateway) |
| http://localhost:8025 | **Mailpit**: bandeja donde llegan los correos que envía el sistema |

Cuentas de demostración:

| Rol | Email | Contraseña |
|---|---|---|
| Administrador | `admin@reservasala.com` | `Admin1234` |
| Empleado | `ana@empresa.com` | `Empleado123` |

Al arrancar se cargan datos de ejemplo: 2 edificios, 6 salas y 4 tipos de equipamiento.

- Para parar: `docker compose down`.
- Para borrar también los datos: `docker compose down -v`.
- Las claves se pueden cambiar copiando `.env.example` como `.env`.

### Opción A2 · Un solo contenedor (como en la Práctica 3)

```bash
docker build -t reservasala .
docker run -p 8000:8000 reservasala
```

Construye la imagen con los 5 servicios dentro de **un contenedor** y abre http://localhost:8000 con las mismas cuentas. Sirve para probarlo rápido; sin Mailpit, los correos se ven en la web, en *Mis notificaciones*.

El `Dockerfile` tiene un argumento `SERVICIO`: por defecto vale `todos` (lo de arriba), y `docker-compose.yml` lo usa con `SERVICIO=auth`, `salas`, etc. para crear **una imagen por microservicio** con solo su código. Mailpit va con la versión fijada (`axllent/mailpit:v1.34.1`), no con `latest`.

### Opción B · Sin Docker (Python 3.11 o superior)

```bash
python -m venv .venv
source .venv/bin/activate          # en Windows: .venv\Scripts\activate
pip install -r requirements.txt
python run_local.py                # arranca los 5 servicios (puertos 8000-8004)
```

Sin Docker no hay servidor de correo: los emails se registran en el log y se pueden consultar en la web, en *Mis notificaciones*.

### Demos y tests

```bash
python main.py       # demo por consola de las clases del dominio (sin API)
python cliente.py    # recorre todos los casos de uso contra la API (con los servicios en marcha)
pytest               # 45 tests: unitarios del dominio + integración de los 5 microservicios
```

---

## Arquitectura

```
                    ┌──────────────────────────────┐
  Navegador /       │        API GATEWAY :8000     │  · punto de entrada único
  cliente.py  ────► │  enruta · valida JWT · /docs │  · bloquea /internal/*
                    └──────┬───────┬───────┬───────┘
          valida token     │       │       │
        ┌──────────────────┘       │       └─────────────────────┐
        ▼                          ▼                             ▼
┌───────────────┐         ┌────────────────┐  ¿salas ocupadas?  ┌────────────────┐
│ AUTENTICACIÓN │         │     SALAS      │ ◄────────────────► │    RESERVAS    │
│ usuarios, JWT │         │ edificios,     │  datos de la sala  │ crear/modificar│
│ roles, bcrypt │         │ salas, equipos │                    │ /cancelar      │
└──────┬────────┘         └───────┬────────┘                    └───────┬────────┘
   auth.db                    salas.db                  reservas.db     │ INotificador
                                                                       ▼
                                                              ┌────────────────┐   SMTP   ┌─────────┐
                                                              │ NOTIFICACIONES │ ───────► │ Mailpit │
                                                              │ NotificadorEmail│          └─────────┘
                                                              └────────────────┘
                                                               notificaciones.db
```

**Principios de microservicios aplicados**

- **Responsabilidad única.** Cada servicio se ocupa de una parte del negocio: usuarios, salas, reservas o notificaciones.
- **Una base de datos por servicio.** Ningún servicio lee las tablas de otro; se comunican solo por **REST/JSON**. Por eso una `Reserva` guarda `id_sala` e `id_usuario`, y no objetos de otros servicios.
- **API Gateway.** Es la única puerta de entrada. En Docker solo se publican el gateway (8000) y Mailpit (8025); el resto de servicios vive en la red interna.
- **Despliegue independiente.** Cada servicio corre en su propio contenedor y tiene su propia imagen (`reservasala/auth`, `reservasala/salas`…).
- **Resiliencia.** Si el servicio de notificaciones falla, la reserva se crea igualmente y el fallo queda registrado en el log. Si cae otro servicio, el sistema responde `503` en lugar de bloquearse.
- **Concurrencia.** Comprobar la disponibilidad y guardar la reserva se hace de forma atómica, así que dos peticiones simultáneas no pueden reservar la misma franja.

### Diseño orientado a objetos (diagrama de clases de la Entrega 1)

| Concepto | Dónde |
|---|---|
| **Herencia y clase abstracta**: `Usuario` (ABC, `obtener_rol()` abstracto) → `Empleado`, `Administrador` | `dominio/usuario.py` |
| **Realización de interfaz**: `INotificador` ← `NotificadorEmail` (y `NotificadorHTTP` en el servicio de reservas) | `dominio/notificacion.py`, `servicios/reservas/service.py` |
| **Composición**: `Edificio` ◆ 0..* `Sala` (borrar el edificio borra sus salas, `ON DELETE CASCADE`) | `dominio/edificio.py` |
| **Agregación**: `Sala` ◇ 0..* `Equipamiento` (el equipamiento existe por sí mismo y lo comparten varias salas) | `dominio/sala.py` |
| **Asociación**: `Empleado` 1 → 0..* `Reserva`; cada `Reserva` es sobre 1 `Sala` | `dominio/usuario.py`, `dominio/reserva.py` |
| **Dependencia**: `ServicioAutenticacion` crea `Token` y autentica `Usuario`; `ServicioReservas` gestiona `Reserva` | `dominio/servicio_autenticacion.py`, `servicios/reservas/service.py` |
| **Enumeraciones**: `Rol` y `EstadoReserva` (PENDIENTE → CONFIRMADA → CANCELADA / FINALIZADA) | `dominio/enums.py` |
| **Encapsulación**: atributos privados (`self.__x`) con propiedades y métodos públicos | todas las clases |

Las reglas de negocio viven en el dominio: solapamientos, aforo, sala habilitada, no reservar en el pasado y no cancelar una reserva ya empezada. Los microservicios reconstruyen los objetos de dominio y los usan; por ejemplo, el servicio de reservas llama a `Empleado.crear_reserva(sala, …)` y a `Sala.esta_disponible(…)`.

Cambios respecto al diagrama de la Entrega 1:

- La composición entre `Edificio` y `Sala` pasa de `1..*` a `0..*`, porque un edificio se da de alta antes que sus salas.
- Algunos métodos reciben el objeto y no su id, o algún parámetro más. La capa de dominio no accede a la base de datos, así que el servicio busca antes lo que hace falta y se lo pasa. Por ejemplo, `crear_sala`, `modificar_sala` y `eliminar_sala` reciben también el `Edificio`; `gestionar_usuario` recibe el `Usuario`; `ver_estadisticas` recibe las salas; `iniciar_sesion` recibe el `ServicioAutenticacion`, y `crear_reserva` recibe además el motivo y el número de asistentes.

---

## Seguridad

- **JWT (HS256)** con `sub`, `email`, `rol`, `iat`, `exp` e `iss`. Caduca a los **30 minutos** (RNF01) y solo se acepta el algoritmo configurado, nunca `none`.
- **Todas las rutas exigen token**, salvo `POST /auth/registro` y `POST /auth/login`.
- **Validación en el gateway.** Antes de reenviar una petición, el gateway pregunta al servicio de autenticación si el token es válido **y si la cuenta sigue activa**. Desactivar a un usuario corta su acceso en el acto, aunque su token aún no haya caducado.
- **Defensa en profundidad.** Cada microservicio vuelve a verificar el JWT por su cuenta.
- **Roles (RNF03).** Solo un administrador gestiona salas, usuarios y estadísticas. Solo un empleado reserva, y solo puede modificar o cancelar **sus propias** reservas (si no, `403`). Nadie puede registrarse como administrador.
- **Contraseñas con bcrypt** (RNF02). Política mínima: 8 caracteres, con letras y números.
- **Protección contra fuerza bruta.** Tras 5 intentos fallidos de inicio de sesión, el email queda bloqueado 5 minutos (`429`).
- **Endpoints `/internal/*`.** Solo los usan los servicios entre sí, con una clave interna que se compara en tiempo constante, y el gateway los bloquea.
- **Contenedores sin root**, cabeceras de seguridad HTTP y validación de todas las entradas con Pydantic.

---

## API (resumen)

La documentación completa e interactiva está en **http://localhost:8000/docs**: pulsa *Authorize* y pega el token.

| Método y ruta | Quién | Requisito |
|---|---|---|
| `POST /auth/registro` · `POST /auth/login` | público | RF01, RF02 |
| `GET /auth/yo` · `PUT /auth/password` | autenticado | |
| `GET /usuarios` · `PATCH /usuarios/{id}/activo` | admin | RF11 |
| `GET /salas/disponibles?inicio&fin&capacidad&equipamiento` | autenticado | RF03 |
| `GET /salas` · `GET /salas/{id}` · `GET /edificios` · `GET /equipamiento` | autenticado | |
| `POST/PUT/DELETE /edificios` · `/salas` · `/equipamiento` · `PATCH /salas/{id}/habilitada` | admin | RF10 |
| `POST /reservas` (409 si está ocupada, 422 si supera el aforo) | empleado | RF04, RF05 |
| `GET /reservas/mias` | autenticado | RF06 |
| `PUT /reservas/{id}` · `DELETE /reservas/{id}` | empleado propietario | RF07, RF08 |
| `GET /notificaciones/mias` · `GET /notificaciones` | autenticado · admin | RF09 |
| `GET /reservas` · `GET /estadisticas` | admin | RF12 |

---

## Estructura del proyecto

```
ReservaSala/
├── Dockerfile                 # SERVICIO=todos (un contenedor) o una imagen por microservicio
├── docker-compose.yml         # levanta los 5 servicios + Mailpit con un comando
├── requirements.txt
├── main.py                    # demo por consola de las clases (Práctica 1)
├── cliente.py                 # cliente de demostración con requests (Práctica 2)
├── run_local.py               # arranque sin Docker
├── reservasala/               # paquete común
│   ├── dominio/               # clases del diagrama: usuario, sala, edificio, reserva…
│   ├── seguridad.py           # dependencias JWT / roles / clave interna
│   ├── api.py  bd.py  cliente_http.py  config.py  tiempo.py
├── servicios/
│   ├── auth/                  # main.py · service.py · repositorio.py
│   ├── salas/
│   ├── reservas/
│   ├── notificaciones/
│   └── gateway/               # main.py + static/index.html (cliente web)
├── tests/                     # test_dominio.py · test_api.py
└── docs/                      # ReservaSala_Presentacion.pdf
```

## Requisitos cubiertos

- **Funcionales:** RF01–RF12, todos implementados y cubiertos por los tests.
- **No funcionales:**
  - RNF01: JWT de 30 min.
  - RNF02: bcrypt.
  - RNF03: roles.
  - RNF04: microservicios con REST/JSON.
  - RNF05: Docker con un solo comando.
  - RNF06: la consulta de disponibilidad se resuelve con una consulta indexada en milisegundos.
  - RNF07: POO y repositorio en GitHub.
  - RNF08: Swagger/OpenAPI.

**Tecnologías:** Python 3.13, FastAPI, Pydantic, PyJWT, bcrypt, httpx, SQLite, Docker y Docker Compose, Mailpit y pytest.
