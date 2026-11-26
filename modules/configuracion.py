"""Carga y acceso centralizado a la configuración externa (config.json)."""
from __future__ import annotations

import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RUTA_CONFIG = RAIZ / "config.json"
RUTA_DATA = RAIZ / "data"


def cargar_config() -> dict:
    if not RUTA_CONFIG.exists():
        raise FileNotFoundError(
            f"No se encontró config.json en {RAIZ}. "
            "Copie el archivo de configuración antes de iniciar."
        )
    with open(RUTA_CONFIG, encoding="utf-8") as fh:
        return json.load(fh)


CFG = cargar_config()

MAX_PJE: float = float(CFG["examen"]["puntaje_maximo"])
N_PREGUNTAS: int = int(CFG["examen"]["preguntas"])
UMBRALES: dict = dict(CFG["umbrales"])
REGLAS: dict = dict(CFG["reglas"])
INST: dict = dict(CFG["institucion"])


def parametros_vigentes(override: dict | None = None) -> dict:
    """Combina los umbrales del archivo con los ajustados en pantalla."""
    p = dict(UMBRALES)
    if override:
        p.update({k: v for k, v in override.items() if v is not None})
    return p


def ruta_logo() -> Path:
    return RAIZ / INST.get("logo", "GRIFO.png")


def asegurar_data() -> Path:
    RUTA_DATA.mkdir(parents=True, exist_ok=True)
    return RUTA_DATA