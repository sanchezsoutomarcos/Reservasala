"""
Arranca los 5 microservicios de ReservaSala en local, SIN Docker.

    pip install -r requirements.txt
    python run_local.py

    Cliente web y API:  http://localhost:8000
    Swagger unificado:  http://localhost:8000/docs

Cada servicio se lanza como un proceso independiente (igual que en Docker cada
uno va en su contenedor). Pulsa Ctrl+C para pararlos todos.

También es lo que ejecuta la imagen Docker por defecto (docker run -p 8000:8000 reservasala),
con GATEWAY_HOST=0.0.0.0 para que el gateway sea accesible desde fuera del contenedor.
"""

import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent

SERVICIOS = [  # (nombre, puerto)
    ("auth", 8001),
    ("salas", 8002),
    ("reservas", 8003),
    ("notificaciones", 8004),
    ("gateway", 8000),
]


def entorno() -> dict:
    env = os.environ.copy()
    env.setdefault("DATA_DIR", str(RAIZ / "data"))
    for nombre, puerto in SERVICIOS:
        if nombre != "gateway":
            env.setdefault(f"{nombre.upper()}_URL", f"http://127.0.0.1:{puerto}")
    env["PYTHONPATH"] = str(RAIZ) + os.pathsep + env.get("PYTHONPATH", "")
    return env


def esperar(puerto: int, segundos: float = 20) -> bool:
    limite = time.time() + segundos
    while time.time() < limite:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{puerto}/salud", timeout=1):
                return True
        except OSError:
            time.sleep(0.3)
    return False


def main() -> int:
    # docker stop envía SIGTERM: se trata como Ctrl+C para parar los servicios ordenadamente
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    procesos = []
    env = entorno()
    try:
        for nombre, puerto in SERVICIOS:
            # Solo el gateway se expone; el resto escucha únicamente en local
            host = os.environ.get("GATEWAY_HOST", "127.0.0.1") if nombre == "gateway" else "127.0.0.1"
            comando = [sys.executable, "-m", "uvicorn", f"servicios.{nombre}.main:app",
                       "--host", host, "--port", str(puerto), "--log-level", "warning"]
            procesos.append(subprocess.Popen(comando, cwd=RAIZ, env=env))
            if not esperar(puerto):
                print(f"✗ El servicio {nombre} no ha arrancado en el puerto {puerto}")
                return 1
            print(f"✓ {nombre:<15} http://127.0.0.1:{puerto}")
        print("\nReservaSala en marcha:")
        print("  · Cliente web ........ http://localhost:8000")
        print("  · Swagger (API) ...... http://localhost:8000/docs")
        print("  · Admin .............. admin@reservasala.com / Admin1234")
        print("  · Empleado demo ...... ana@empresa.com / Empleado123")
        print("\nCtrl+C para parar.\n")
        while all(p.poll() is None for p in procesos):
            time.sleep(0.5)
        print("Un servicio se ha detenido; parando el resto.")
        return 1
    except KeyboardInterrupt:
        print("\nParando servicios...")
        return 0
    finally:
        for p in procesos:
            if p.poll() is None:
                if os.name == "nt":
                    p.terminate()
                else:
                    p.send_signal(signal.SIGINT)
        for p in procesos:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()


if __name__ == "__main__":
    sys.exit(main())
