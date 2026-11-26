"""
Genera el archivo .env con las credenciales hasheadas (bcrypt).

Uso interactivo (recomendado, la clave no queda en el historial):
    python scripts/crear_usuario.py

Uso por argumentos:
    python scripts/crear_usuario.py --usuario admin --clave "..." --nombre "..."
"""
from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

import bcrypt

RAIZ = Path(__file__).resolve().parent.parent
ENV = RAIZ / ".env"


def main() -> int:
    ap = argparse.ArgumentParser(description="Crear credenciales del sistema.")
    ap.add_argument("--usuario", default=None)
    ap.add_argument("--clave", default=None)
    ap.add_argument("--nombre", default=None)
    args = ap.parse_args()

    usuario = args.usuario or input("Usuario [admin]: ").strip() or "admin"
    clave = args.clave or getpass.getpass("Clave: ")
    if len(clave) < 8:
        print("ERROR: la clave debe tener al menos 8 caracteres.")
        return 1
    nombre = args.nombre or input("Nombre completo del responsable: ").strip()
    if not nombre:
        nombre = "Administrador del Área de Procesamiento de Datos"

    hash_ = bcrypt.hashpw(clave.encode("utf-8"), bcrypt.gensalt(rounds=12))

    if ENV.exists():
        resp = input(f"{ENV} ya existe. ¿Sobrescribir? (s/N): ").strip().lower()
        if resp != "s":
            print("Operación cancelada.")
            return 0

    contenido = (
        "# Credenciales del sistema Analisis de Sumativos CEPUNT-UNT\n"
        "# NO versionar este archivo. Generado por scripts/crear_usuario.py\n"
        f"APP_USER={usuario}\n"
        f"APP_PASSWORD_HASH={hash_.decode('utf-8')}\n"
        f'APP_NOMBRE_RESPONSABLE="{nombre}"\n'
        "APP_SESSION_MINUTOS=120\n"
    )
    ENV.write_text(contenido, encoding="utf-8")
    print(f"\nOK: credenciales creadas en {ENV}")
    print("Usuario:", usuario)
    print("Ejecute ahora: streamlit run app.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())