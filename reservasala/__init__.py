"""
ReservaSala - Sistema de gestión de reservas de salas de reuniones para empresas.

Paquete común compartido por todos los microservicios:
    - dominio/   -> clases del diagrama de clases (POO, Práctica 1)
    - config     -> configuración leída de variables de entorno
    - tiempo     -> utilidades de fecha y hora (zona horaria de la empresa)
    - bd         -> clase base para la persistencia en SQLite
    - seguridad  -> dependencias FastAPI para JWT, roles y clave interna (Práctica 4)
    - api        -> fábrica de aplicaciones FastAPI y manejo de errores (Práctica 2)
    - cliente_http -> comunicación REST entre microservicios
"""

__version__ = "1.0.0"
