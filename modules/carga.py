"""
================================================================================
 MÓDULO DE CARGA, VALIDACIÓN Y EMPAREJAMIENTO
 Sistema "Análisis de Sumativos" · CEPUNT - UNT
 Área de Procesamiento de Datos
--------------------------------------------------------------------------------
 CORRECCIÓN v2.1
   * emparejar() ahora acepta indistintamente la columna 'puntaje' (archivo
     recién leído) o 'Pje. S-x' (marco ya consolidado), tanto en el archivo
     BASE como en el NUEVO. Se corrige el ErrorArchivo:
       "No se encontró la columna 'Pje. S-1' para el emparejamiento."
   * Deduplicación por carnet con registro explícito (no silenciosa).
   * Verificación de identidad por mapa de carnets (sin desalineación de índice).
--------------------------------------------------------------------------------
 Este módulo NO reconstruye aciertos ni penalizaciones: se trabaja únicamente
 con el PUNTAJE FINAL reportado por CEPUNT.
================================================================================
"""
from __future__ import annotations

import io
import re
import unicodedata
from typing import Iterable

import numpy as np
import pandas as pd

from modules.configuracion import MAX_PJE, N_PREGUNTAS, RAIZ, asegurar_data

# ------------------------------------------------------------------ constantes
COLUMNAS_REQ: list[str] = ["escuela", "tipo", "area", "carnet", "nombre", "puntaje"]
COLS_ID: list[str] = ["escuela", "tipo", "area", "carnet", "nombre"]

ETIQUETAS: dict[str, str] = {
    "s1": "Sumativo I",
    "s2": "Sumativo II",
    "s3": "Sumativo III",
}
CLAVES: dict[str, str] = {v: k for k, v in ETIQUETAS.items()}

RUTA_PLANTILLAS = RAIZ / "data" / "plantillas"


class ErrorArchivo(ValueError):
    """Error BLOQUEANTE: el archivo no cumple la estructura institucional."""


# ============================================================ normalización
def _sin_acentos(texto: str) -> str:
    s = unicodedata.normalize("NFKD", str(texto))
    return "".join(c for c in s if not unicodedata.combining(c))


def _normalizar_columna(nombre: str) -> str:
    """'Área ' -> 'area' ; 'Pje. S-1' -> 'pje_s-1' ; 'N° Carnet' -> 'no_carnet'."""
    s = _sin_acentos(str(nombre)).strip().lower()
    s = re.sub(r"[.\u00b0\u00ba]", "", s)
    s = re.sub(r"[\s\-/]+", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    return s


_ALIAS = {
    "codigo_de_escuela": "escuela",
    "cod_escuela": "escuela",
    "escuela_profesional": "escuela",
    "carrera": "escuela",
    "area_academica": "area",
    "n_carnet": "carnet",
    "no_carnet": "carnet",
    "numero_carnet": "carnet",
    "dni": "carnet",
    "apellidos_y_nombres": "nombre",
    "apellidos_nombres": "nombre",
    "postulante": "nombre",
    "puntaje_final": "puntaje",
    "puntaje_total": "puntaje",
    "pje": "puntaje",
    "score": "puntaje",
}


def _texto(valor) -> str:
    """Convierte a texto limpio sin arrastrar '.0' de los floats de Excel."""
    if valor is None:
        return ""
    if isinstance(valor, float):
        if np.isnan(valor):
            return ""
        if float(valor).is_integer():
            return str(int(valor))
    s = str(valor).strip()
    if s.lower() in ("nan", "none", "nat"):
        return ""
    return s


def _limpiar_carnet(valor) -> str:
    s = _texto(valor)
    s = re.sub(r"\.0+$", "", s)
    s = re.sub(r"\s+", "", s)
    return s


def _limpiar_nombre(valor) -> str:
    s = _texto(valor).upper()
    return re.sub(r"\s+", " ", s).strip()


# ============================================================ lectura
def leer_excel(archivo, etiqueta: str) -> pd.DataFrame:
    """
    Lee un archivo Excel y valida su estructura.

    Devuelve un DataFrame con exactamente:
        escuela, tipo, area, carnet, nombre, puntaje
    attrs['etiqueta'] conserva el nombre del sumativo.
    """
    try:
        crudo = pd.read_excel(archivo, dtype=object, engine="openpyxl")
    except Exception as exc:                                    # noqa: BLE001
        raise ErrorArchivo(
            f"[{etiqueta}] No se pudo leer el archivo Excel: {exc}") from exc

    if crudo.empty:
        raise ErrorArchivo(f"[{etiqueta}] El archivo está vacío.")

    originales = list(crudo.columns)
    normalizadas = [_normalizar_columna(c) for c in originales]
    crudo.columns = [_ALIAS.get(c, c) for c in normalizadas]

    faltantes = [c for c in COLUMNAS_REQ if c not in crudo.columns]
    if faltantes:
        raise ErrorArchivo(
            f"[{etiqueta}] Faltan columnas obligatorias: {', '.join(faltantes)}.\n\n"
            f"El archivo debe contener: {', '.join(COLUMNAS_REQ)}.\n"
            f"Columnas encontradas: {', '.join(str(c) for c in originales)}")

    df = crudo[COLUMNAS_REQ].copy()
    for col in ("escuela", "tipo", "area"):
        df[col] = df[col].apply(_texto)
    df["carnet"] = df["carnet"].apply(_limpiar_carnet)
    df["nombre"] = df["nombre"].apply(_limpiar_nombre)
    df["puntaje"] = pd.to_numeric(df["puntaje"], errors="coerce")

    sin_carnet = int((df["carnet"] == "").sum())
    df = df[df["carnet"] != ""].reset_index(drop=True)

    if df.empty:
        raise ErrorArchivo(
            f"[{etiqueta}] Ningún registro tiene carnet válido; "
            "no es posible realizar el análisis.")

    df.attrs["etiqueta"] = etiqueta
    df.attrs["sin_carnet"] = sin_carnet
    df.attrs["columnas_originales"] = originales
    return df


# ============================================================ validación
def validar(df: pd.DataFrame, etiqueta: str) -> dict:
    """Control de calidad PREVIO a cualquier análisis. Nada se descarta en silencio."""
    p = pd.to_numeric(df["puntaje"], errors="coerce")
    filas: list[tuple] = []

    for idx, fila in df.iterrows():
        v = p.loc[idx]
        if pd.isna(v):
            filas.append((etiqueta, fila["carnet"], fila["nombre"],
                          "Puntaje no numérico: excluido del cálculo"))
        elif v < 0:
            filas.append((etiqueta, fila["carnet"], fila["nombre"],
                          f"Puntaje negativo ({v}): fuera del rango [0, {MAX_PJE}]"))
        elif v > MAX_PJE:
            filas.append((etiqueta, fila["carnet"], fila["nombre"],
                          f"Puntaje {v} fuera del rango [0, {MAX_PJE}]: "
                          "excede el máximo del examen"))

    duplicados = df[df.duplicated("carnet", keep=False)]
    for _, fila in duplicados.iterrows():
        filas.append((etiqueta, fila["carnet"], fila["nombre"],
                      "Carnet duplicado dentro del archivo: verificar antes de comparar"))

    for _ in range(int(df.attrs.get("sin_carnet", 0))):
        filas.append((etiqueta, "—", "—",
                      "Registro sin carnet: no emparejable, retirado del análisis"))

    alertas = pd.DataFrame(filas, columns=["sumativo", "carnet", "nombre", "motivo"])
    validos = p.dropna()

    return {
        "etiqueta": etiqueta,
        "n": int(len(df)),
        "n_validos": int(len(validos)),
        "n_no_numericos": int(p.isna().sum()),
        "alertas": alertas,
        "duplicados": int(duplicados["carnet"].nunique()),
        "max_obs": float(validos.max()) if len(validos) else np.nan,
        "min_obs": float(validos.min()) if len(validos) else np.nan,
        "media": round(float(validos.mean()), 3) if len(validos) else np.nan,
        "mediana": round(float(validos.median()), 3) if len(validos) else np.nan,
        "desv": round(float(validos.std()), 3) if len(validos) else np.nan,
        "escuelas": int(df["escuela"].nunique()),
    }


def consolidar_alertas(*reportes: dict | None) -> pd.DataFrame:
    partes = [r["alertas"] for r in reportes
              if isinstance(r, dict) and len(r.get("alertas", []))]
    if not partes:
        return pd.DataFrame(columns=["sumativo", "carnet", "nombre", "motivo"])
    return pd.concat(partes, ignore_index=True)


def resumen_calidad(reportes: Iterable[dict]) -> pd.DataFrame:
    filas = []
    for r in reportes:
        if not r:
            continue
        filas.append({
            "Sumativo": r["etiqueta"],
            "Registros": r["n"],
            "Puntajes válidos": r["n_validos"],
            "No numéricos": r["n_no_numericos"],
            "Carnets duplicados": r["duplicados"],
            "Escuelas": r["escuelas"],
            "Máximo": r["max_obs"],
            "Mínimo": r["min_obs"],
            "Media": r["media"],
            "Mediana": r["mediana"],
            "Desv. estándar": r["desv"],
            "Observaciones": len(r["alertas"]),
        })
    return pd.DataFrame(filas)


# ============================================================ emparejamiento
def _resolver_columna_puntaje(df: pd.DataFrame, etiqueta_col: str,
                              nombre_archivo: str) -> tuple[pd.DataFrame, str]:
    """
    CORRECCIÓN CENTRAL del bug.

    Acepta cualquiera de estas situaciones y devuelve el marco con la columna
    ya renombrada a 'Pje. S-x':

      a) El archivo trae 'puntaje'  (caso normal: salida de leer_excel).
      b) El marco ya trae 'Pje. S-x' (caso de marcos consolidados).
      c) Trae otra columna 'Pje. ...' única (se reutiliza).

    Si no hay ninguna columna de puntaje utilizable, lanza ErrorArchivo con
    un mensaje que lista las columnas realmente disponibles.
    """
    if etiqueta_col in df.columns:
        return df, etiqueta_col

    if "puntaje" in df.columns:
        return df.rename(columns={"puntaje": etiqueta_col}), etiqueta_col

    candidatas = [c for c in df.columns
                  if str(c).strip().lower().startswith("pje")]
    if len(candidatas) == 1:
        return df.rename(columns={candidatas[0]: etiqueta_col}), etiqueta_col

    raise ErrorArchivo(
        f"[{nombre_archivo}] No se encontró la columna '{etiqueta_col}' ni 'puntaje'. "
        f"Columnas disponibles: {', '.join(map(str, df.columns))}")


def emparejar(df_base: pd.DataFrame,
              df_nuevo: pd.DataFrame,
              et_base: str = "S-1",
              et_nuevo: str = "S-2") -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Une dos marcos por CARNET (inner join) y reporta los no emparejados.

    Los datos de identidad (escuela, tipo, area, nombre) se toman del archivo
    MÁS RECIENTE (df_nuevo), pues reflejan la inscripción vigente.

    Devuelve
    --------
    (emparejados, no_emparejados)
      emparejados    : COLS_ID + 'Pje. base' + 'Pje. nuevo' + 'Alerta'
      no_emparejados : carnet, nombre, escuela, motivo
    """
    col_b = f"Pje. {et_base}"
    col_n = f"Pje. {et_nuevo}"

    if df_base is None or df_nuevo is None:
        raise ErrorArchivo("Debe cargar ambos archivos antes de emparejar.")
    if "carnet" not in df_base.columns or "carnet" not in df_nuevo.columns:
        raise ErrorArchivo("Ambos archivos deben contener la columna 'carnet'.")

    # --- resolución simétrica de la columna de puntaje (ANTES fallaba aquí) ---
    b, col_b = _resolver_columna_puntaje(df_base.copy(), col_b, et_base)
    n, col_n = _resolver_columna_puntaje(df_nuevo.copy(), col_n, et_nuevo)

    b["carnet"] = b["carnet"].astype(str)
    n["carnet"] = n["carnet"].astype(str)

    # --- deduplicación defensiva con constancia expresa ---
    dup_b = b[b.duplicated("carnet", keep=False)]
    dup_n = n[n.duplicated("carnet", keep=False)]
    b = b.drop_duplicates(subset="carnet", keep="first")
    n = n.drop_duplicates(subset="carnet", keep="first")

    izquierda = b[["carnet", col_b] +
                  [c for c in COLS_ID if c != "carnet" and c in b.columns]]
    derecha = n[["carnet", col_n] +
                [c for c in COLS_ID if c != "carnet" and c in n.columns]]

    pares = izquierda.merge(derecha, on="carnet", how="inner",
                            suffixes=("", "_nuevo"))

    # Identidad vigente: prevalece el archivo más reciente
    for col in ("escuela", "tipo", "area", "nombre"):
        alt = f"{col}_nuevo"
        if alt in pares.columns:
            pares[col] = pares[alt].where(pares[alt].notna(), pares.get(col))
            pares = pares.drop(columns=[alt])
        if col not in pares.columns:
            pares[col] = ""

    # Verificación aproximada de identidad (por mapa, sin desalinear índices)
    mapa_nombre = n.set_index("carnet")["nombre"].astype(str).str.upper().str[:14]
    referencia = pares["carnet"].map(mapa_nombre).fillna("")
    coincide = pares["nombre"].astype(str).str.upper().str[:14].values == referencia.values

    avisos = np.where(coincide, "", "Nombre difiere entre archivos: verificar identidad")
    avisos = avisos.astype(object)

    # Constancia de los carnets duplicados retirados
    if len(dup_b):
        m = pares["carnet"].isin(set(dup_b["carnet"]))
        avisos[m.values] = np.char.add(
            avisos[m.values].astype(str),
            f" | Carnet duplicado en {et_base}: se conservó el primer registro")
    if len(dup_n):
        m = pares["carnet"].isin(set(dup_n["carnet"]))
        avisos[m.values] = np.char.add(
            avisos[m.values].astype(str),
            f" | Carnet duplicado en {et_nuevo}: se conservó el primer registro")

    pares["Alerta"] = [str(a).strip(" |") for a in avisos]

    orden = COLS_ID + [col_b, col_n, "Alerta"]
    pares = pares[[c for c in orden if c in pares.columns]].reset_index(drop=True)

    # ---------------- no emparejados (nunca se descartan en silencio)
    set_b, set_n = set(b["carnet"]), set(n["carnet"])
    filas = []
    for _, f in b[~b["carnet"].isin(set_n)].iterrows():
        filas.append((f["carnet"], f.get("nombre", ""), f.get("escuela", ""),
                      f"Presente en {et_base}, ausente en {et_nuevo}"))
    for _, f in n[~n["carnet"].isin(set_b)].iterrows():
        filas.append((f["carnet"], f.get("nombre", ""), f.get("escuela", ""),
                      f"Presente en {et_nuevo}, ausente en {et_base}"))
    no_pares = pd.DataFrame(filas, columns=["carnet", "nombre", "escuela", "motivo"])

    return pares, no_pares


def consolidar_tres(d1: pd.DataFrame, d2: pd.DataFrame, d3: pd.DataFrame
                    ) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Empareja los tres sumativos por carnet.

    Devuelve (marco con S-1, S-2 y S-3, no_emparejados_12, no_emparejados_23)
    """
    pares12, nop12 = emparejar(d1, d2, "S-1", "S-2")
    base = pares12[COLS_ID + ["Pje. S-1", "Pje. S-2"]]
    pares23, nop23 = emparejar(base, d3, "S-2", "S-3")

    mapa_s1 = pares12.set_index("carnet")["Pje. S-1"]
    pares23["Pje. S-1"] = pares23["carnet"].map(mapa_s1)

    orden = COLS_ID + ["Pje. S-1", "Pje. S-2", "Pje. S-3", "Alerta"]
    pares23 = pares23[[c for c in orden if c in pares23.columns]].reset_index(drop=True)
    return pares23, nop12, nop23


# ============================================================ plantillas
def _dar_formato_excel(buf: io.BytesIO, hojas: dict[str, pd.DataFrame]) -> bytes:
    buf.seek(0)
    salida = io.BytesIO()
    with pd.ExcelWriter(salida, engine="xlsxwriter") as writer:
        fmt_hdr = writer.book.add_format({
            "bold": True, "bg_color": "#1a237e", "font_color": "white",
            "border": 1, "valign": "vcenter", "align": "center"})
        fmt_num = writer.book.add_format({"num_format": "0.000"})
        for nombre, datos in hojas.items():
            hoja = nombre[:31]
            datos.to_excel(writer, index=False, sheet_name=hoja)
            ws = writer.sheets[hoja]
            for j, col in enumerate(datos.columns):
                ws.write(0, j, str(col), fmt_hdr)
                ancho = 42 if col == "nombre" else (
                    95 if col == "instrucciones" else 14)
                ws.set_column(j, j, ancho, fmt_num if col == "puntaje" else None)
            ws.freeze_panes(1, 0)
    return salida.getvalue()


def plantilla(etiqueta: str = "S-1") -> bytes:
    """Excel de ejemplo con la estructura institucional exacta."""
    ejemplo = pd.DataFrame({
        "escuela": [1, 1, 1, 1, 1, 19, 21, 22, 23],
        "tipo": [""] * 9,
        "area": [4, 4, 4, 4, 4, 1, 1, 2, 2],
        "carnet": ["142375", "26175", "29375", "100275", "261075",
                   "140175", "20875", "80775", "84675"],
        "nombre": [
            "ALAYO AGUILAR CARLA MASSIEL",
            "REYES ROJAS ADRIANA ANTHONELLA",
            "HERRERA ILQUIMICHE FABRICIO SEBASTIAN",
            "CABRERA CESPEDES ASTRID ALESSANDRA",
            "MURGA VALVERDE JORGE NICOLAS",
            "VASQUEZ SANCHEZ JORGE LUIS",
            "RODRIGUEZ ALFARO RONALD IGNACIO",
            "MAMANI MAMANI LEONARD CARLOS DANIEL",
            "ENRIQUEZ CHUECA MARIANA ALEJANDRA",
        ],
        "puntaje": [206.0, 192.0, 191.2, 188.0, 183.0,
                    155.998, 155.998, 71.370, 71.370],
    })
    instrucciones = pd.DataFrame({"instrucciones": [
        f"Sistema Análisis de Sumativos CEPUNT - UNT · Plantilla {etiqueta}",
        "Las 6 columnas son OBLIGATORIAS: escuela, tipo, area, carnet, nombre, puntaje.",
        "La columna 'tipo' puede quedar vacía, pero debe existir.",
        f"El puntaje debe estar entre 0 y {MAX_PJE} (examen de {N_PREGUNTAS} preguntas).",
        "El carnet es la clave de emparejamiento entre los tres archivos.",
        "Los empates se evalúan con parte entera y decimal entre carreras DIFERENTES.",
        "No modifique los nombres de los encabezados.",
        "Elimine esta hoja 'instrucciones' antes de cargar el archivo (opcional).",
    ]})
    return _dar_formato_excel(io.BytesIO(), {"Resultados": ejemplo,
                                             "instrucciones": instrucciones})


def guardar_plantillas() -> list[str]:
    carpeta = RUTA_PLANTILLAS
    carpeta.mkdir(parents=True, exist_ok=True)
    rutas = []
    for clave, etiqueta in ETIQUETAS.items():
        destino = carpeta / f"plantilla_{clave}.xlsx"
        destino.write_bytes(plantilla(etiqueta))
        rutas.append(str(destino))
    return rutas


# ============================================================ datos sintéticos
def generar_demo(n: int = 500, semilla: int = 2027) -> dict[str, pd.DataFrame]:
    """Conjunto sintético de los 3 sumativos, con empates y casos límite incluidos."""
    rng = np.random.default_rng(semilla)
    escuelas = [1, 2, 3, 4, 5, 19, 20, 21, 22, 23, 24, 25]
    areas = {1: 4, 2: 4, 3: 4, 4: 4, 5: 4,
             19: 1, 20: 1, 21: 1, 22: 2, 23: 2, 24: 2, 25: 3}
    apellidos = ["ALAYO", "REYES", "HERRERA", "CABRERA", "MURGA", "URBINA",
                 "VASQUEZ", "RODRIGUEZ", "MAMANI", "ENRIQUEZ", "VALVERDE",
                 "GARCIA", "TORRES", "MENA", "SALAS", "PEREZ", "GOMEZ",
                 "CASTRO", "RUIZ", "PINTO", "LEON", "CHAVEZ", "RIOS", "NAVARRO"]
    nombres = ["CARLA", "ADRIANA", "FABRICIO", "ASTRID", "JORGE", "SEBASTIAN",
               "LUIS", "RONALD", "LEONARD", "MARIANA", "JIMENA", "ZELENE",
               "MARIA", "JOSE", "ELENA", "DIEGO", "LUCIA", "ANDRES"]

    esc = rng.choice(escuelas, size=n)
    carnets = [str(int(c)) for c in rng.choice(
        np.arange(20000, 400000), size=n, replace=False)]
    noms = [f"{rng.choice(apellidos)} {rng.choice(apellidos)} "
            f"{rng.choice(nombres)} {rng.choice(nombres)}" for _ in range(n)]

    base = np.clip(rng.normal(190, 62, n), 5, MAX_PJE)
    s1 = np.round(base, 3)
    s2 = np.clip(base + rng.normal(6, 26, n), 0, MAX_PJE).round(3)
    s3 = np.clip(s2 + rng.normal(4, 24, n), 0, MAX_PJE).round(3)

    # Casos deliberados para verificar el modelo estadístico
    s2[0], s3[0] = 350.0, 407.900
    s1[1], s2[1], s3[1] = 192.0, 220.0, 239.0
    s1[2], s2[2], s3[2] = 191.2, 191.4, 191.9
    s1[3], s2[3], s3[3] = 188.0, 50.0, 10.0
    s1[4], s2[4], s3[4] = 183.0, 170.0, 160.0
    s1[5], s2[5] = 20.0, 55.0
    esc[6], esc[7] = 19, 21
    s3[6] = s3[7] = 155.998
    esc[8], esc[9] = 22, 23
    s3[8] = s3[9] = 71.370
    s3[10] = MAX_PJE + 2.1
    s2[11] = np.nan

    marcos = {}
    for clave, valores in (("s1", s1), ("s2", s2), ("s3", s3)):
        marcos[clave] = pd.DataFrame({
            "escuela": [str(e) for e in esc],
            "tipo": [""] * n,
            "area": [str(areas[int(e)]) for e in esc],
            "carnet": carnets,
            "nombre": noms,
            "puntaje": valores,
        })
        marcos[clave].attrs["etiqueta"] = ETIQUETAS[clave]
        marcos[clave].attrs["sin_carnet"] = 0
    return marcos


def exportar_demo(carpeta=None) -> list[str]:
    destino = asegurar_data() / "demo" if carpeta is None else carpeta
    destino.mkdir(parents=True, exist_ok=True)
    rutas = []
    for clave, df in generar_demo().items():
        archivo = destino / f"demo_{clave}.xlsx"
        archivo.write_bytes(_dar_formato_excel(io.BytesIO(), {"Resultados": df}))
        rutas.append(str(archivo))
    return rutas