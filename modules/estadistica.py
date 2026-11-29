"""
================================================================================
 MODULO ESTADISTICO
 Sistema "Analisis de Puntajes de Sumativos" - CEPUNT / UNT
 Area de Procesamiento de Datos
--------------------------------------------------------------------------------
 Version 2.3

 CAMBIO INSTITUCIONAL DE ESTA VERSION:
   La funcion empates() ahora reporta TODOS los empates de puntaje:
     * Empates entre DIFERENTES carreras.
     * Empates dentro de la MISMA carrera.  <-- ANTES SE OCULTABAN
   Ambos casos son relevantes para la adjudicacion de vacantes. El empate
   intra-carrera es incluso mas critico, porque los postulantes compiten
   exactamente por el mismo cupo.
   Se agrega la columna "Tipo de empate" para distinguir cada situacion.

 Modelo jerarquico R0..R5 sobre el PUNTAJE FINAL (escala comun 0 - 407.9):
   R0  floor(P_base) == floor(P_nuevo)                  -> Mantuvo su puntaje
   R1  |delta| < tau                                    -> Mantuvo su puntaje
   R2  delta >= salto_sub  o  delta <= -salto_baj       -> Desproporcionada
   R3  delta% >= rel_sub   o  |delta%| >= rel_baj       -> Desproporcionada
   R4  |delta| >= max(piso, percentil(|delta| cohorte)) -> Desproporcionada
   R5  resto                                            -> Proporcional
================================================================================
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from modules.configuracion import MAX_PJE, REGLAS, parametros_vigentes

# ------------------------------------------------------------------ categorias
CAT_SUB_DES = "Subió en forma desproporcionada"
CAT_SUB_PRO = "Subió en forma proporcionada"
CAT_MANTUVO = "Mantuvo su puntaje"
CAT_BAJ_PRO = "Bajó en forma proporcional"
CAT_BAJ_DES = "Bajó en forma desproporcionada"
CAT_SIN_DATO = "Sin dato suficiente"

CATEGORIAS = [CAT_SUB_DES, CAT_SUB_PRO, CAT_MANTUVO, CAT_BAJ_PRO, CAT_BAJ_DES]

COLORES = {
    CAT_SUB_DES: "#1a237e",
    CAT_SUB_PRO: "#42a5f5",
    CAT_MANTUVO: "#9e9e9e",
    CAT_BAJ_PRO: "#ef9a9a",
    CAT_BAJ_DES: "#b71c1c",
}

CRITERIOS = {
    "R0": "R0 - Parte entera igual (regla CEPUNT)",
    "R1": "R1 - Cambio bajo el umbral de ruido de medicion",
    "R2": "R2 - Salto grande en puntos (umbral asimetrico)",
    "R3": "R3 - Cambio relativo extremo respecto al puntaje base",
    "R4": "R4 - Salto atipico respecto a la cohorte",
    "R5": "R5 - Cambio mesurado",
}

# Etiquetas de la columna "Tipo de empate"
EMP_DIFERENTES = "Entre diferentes carreras"
EMP_MISMA = "Dentro de la misma carrera"


# ============================================================ utilidades
def _serie(valores, indice) -> pd.Series:
    """Convierte ndarray / escalar / lista en Series alineada al indice dado."""
    if isinstance(valores, pd.Series):
        return valores.reindex(indice)
    return pd.Series(np.asarray(valores), index=indice)


def _bandera(condicion, indice) -> pd.Series:
    """Normaliza una condicion booleana a Series bool sin NaN."""
    return _serie(condicion, indice).fillna(False).astype(bool)


# ============================================================ clasificacion
def clasificar(df: pd.DataFrame, col_base: str, col_nueva: str,
               sufijo: str = "", params: dict | None = None,
               usar_floor: bool | None = None,
               usar_atipico: bool | None = None) -> pd.DataFrame:
    """Clasifica la transicion col_base -> col_nueva aplicando R0..R5."""
    u = parametros_vigentes(params)
    tau = float(u["tau_pts"])
    s_sub = float(u["salto_sub_pts"])
    s_baj = float(u["salto_baj_pts"])
    r_sub = float(u["rel_sub_pct"])
    r_baj = float(u["rel_baj_pct"])
    pct = float(u["percentil_salto"])
    piso = float(u["piso_atipico_pts"])

    if usar_floor is None:
        usar_floor = REGLAS["usar_floor_institucional"]
    if usar_atipico is None:
        usar_atipico = REGLAS["usar_salto_atipico"]

    out = df.copy()
    idx = out.index

    Pb = pd.to_numeric(out[col_base], errors="coerce")
    Pn = pd.to_numeric(out[col_nueva], errors="coerce")
    d = Pn - Pb

    # ---------- cambio relativo (sin fillna con ndarray) ----------
    denominador = Pb.where(Pb != 0)
    rel = d / denominador * 100.0
    rel = rel.mask((Pb == 0) & (Pn > 0), np.inf)
    rel = rel.mask((Pb == 0) & (Pn <= 0), 0.0)
    rel = rel.mask(rel.isna(), 0.0)
    rel_visible = rel.replace([np.inf, -np.inf], np.nan)

    # ---------- corte de atipicidad de la cohorte (R4) ----------
    abs_d = d.abs().dropna()
    if len(abs_d):
        corte = max(piso, float(np.percentile(abs_d.to_numpy(), pct)))
    else:
        corte = piso

    valido = _bandera(Pb.notna() & Pn.notna(), idx)

    # ---------- reglas ----------
    if usar_floor:
        r0 = _bandera(np.floor(Pb) == np.floor(Pn), idx)
    else:
        r0 = pd.Series(False, index=idx, dtype=bool)

    r1 = _bandera(d.abs() < tau, idx)
    r2 = _bandera((d >= s_sub) | (d <= -s_baj), idx)
    r3 = _bandera(((d > 0) & (rel >= r_sub)) | ((d < 0) & (-rel >= r_baj)), idx)

    if usar_atipico:
        r4 = _bandera(d.abs() >= corte, idx)
    else:
        r4 = pd.Series(False, index=idx, dtype=bool)

    estable = (r0 | r1) & valido
    desprop = (r2 | r3 | r4) & valido
    sube = _bandera(d > 0, idx)
    baja = _bandera(d < 0, idx)

    # ---------- categoria ----------
    cat_arr = np.select(
        [estable,
         desprop & sube,
         (~desprop) & sube & valido,
         desprop & baja,
         (~desprop) & baja & valido],
        [CAT_MANTUVO, CAT_SUB_DES, CAT_SUB_PRO, CAT_BAJ_DES, CAT_BAJ_PRO],
        default=CAT_SIN_DATO,
    )
    out["Análisis Puntajes" + sufijo] = pd.Categorical(
        _serie(cat_arr, idx).astype(str),
        categories=CATEGORIAS + [CAT_SIN_DATO],
    )

    # ---------- regla que determino la decision ----------
    regla_arr = np.select(
        [~valido, r0, r1, r2, r3, r4],
        ["-", "R0", "R1", "R2", "R3", "R4"],
        default="R5",
    )
    regla = _serie(regla_arr, idx).astype(str)

    detalle = {
        "R0": CRITERIOS["R0"],
        "R1": CRITERIOS["R1"] + " (tau = " + format(tau, "g") + " pts)",
        "R2": (CRITERIOS["R2"] + " (+" + format(s_sub, "g") +
               " / -" + format(s_baj, "g") + " pts)"),
        "R3": (CRITERIOS["R3"] + " (+" + format(r_sub, "g") +
               "% / -" + format(r_baj, "g") + "%)"),
        "R4": (CRITERIOS["R4"] + " (>= " + format(corte, ".2f") +
               " pts, P" + format(pct, "g") + ")"),
        "R5": CRITERIOS["R5"],
        "-": "Puntaje faltante en alguno de los sumativos",
    }

    # ---------- columnas de sustento ----------
    out["Δ puntos" + sufijo] = d.round(3)
    out["Δ %" + sufijo] = rel_visible.round(2)
    out["% logro base" + sufijo] = (Pb / MAX_PJE * 100).round(2)
    out["% logro nuevo" + sufijo] = (Pn / MAX_PJE * 100).round(2)
    out["Regla" + sufijo] = regla
    out["Criterio" + sufijo] = _serie(
        [detalle.get(r, "") for r in regla], idx)

    # ---------- alertas de calidad ----------
    if "Alerta" in out.columns:
        previa = out["Alerta"].astype(str)
    else:
        previa = pd.Series("", index=idx, dtype=object)
    previa = previa.replace({"nan": "", "None": ""}).fillna("").str.strip()

    excede_txt = "Puntaje excede el maximo " + format(MAX_PJE, "g")
    excede = _serie(np.where(Pn > MAX_PJE, excede_txt, ""), idx)
    excede = excede.fillna("").astype(str).str.strip()

    partes = []
    for a, b_ in zip(previa.tolist(), excede.tolist()):
        trozos = [t for t in (a, b_) if t]
        partes.append(" | ".join(trozos))
    out["Alerta"] = pd.Series(partes, index=idx, dtype=object)

    out.attrs["corte_atipico"] = round(corte, 3)
    out.attrs["parametros"] = u
    return out


def analizar_transicion(pares: pd.DataFrame, et_base: str, et_nuevo: str,
                        params: dict | None = None) -> pd.DataFrame:
    """Atajo: clasifica la transicion entre dos sumativos consecutivos."""
    col_base = "Pje. " + et_base
    col_nueva = "Pje. " + et_nuevo
    sufijo = " (" + et_base + " y " + et_nuevo + ")"
    return clasificar(pares, col_base, col_nueva,
                      sufijo=sufijo, params=params)


# ============================================================ EMPATES
def empates(df: pd.DataFrame, decimales: int | None = None) -> pd.DataFrame:
    """
    Detecta TODOS los empates de puntaje, con parte entera y decimal.

    CORRECCION INSTITUCIONAL (v2.3):
      Se reportan tanto los empates entre DIFERENTES carreras como los
      empates dentro de la MISMA carrera. Antes estos ultimos se ocultaban,
      lo cual era incorrecto: dos postulantes de la misma carrera con igual
      puntaje compiten por el mismo cupo y el empate debe conocerse.

    Agrega la columna 'Tipo de empate' con dos valores posibles:
      * 'Entre diferentes carreras'
      * 'Dentro de la misma carrera'

    Orden: puntaje descendente, luego escuela ascendente.
    """
    if decimales is None:
        decimales = REGLAS["decimales_empate"]

    cols_salida = list(df.columns) + ["Tipo de empate"]

    if df is None or df.empty or "puntaje" not in df.columns:
        return pd.DataFrame(columns=cols_salida)

    d = df.copy()
    d["_p"] = pd.to_numeric(d["puntaje"], errors="coerce").round(decimales)
    d = d.dropna(subset=["_p"])
    if d.empty:
        return pd.DataFrame(columns=cols_salida)

    grupos = d.groupby("_p")

    # Se conservan TODOS los grupos con mas de un postulante.
    # YA NO se filtra por numero de escuelas distintas.
    g = grupos.filter(lambda x: len(x) > 1)
    if g.empty:
        return pd.DataFrame(columns=cols_salida)

    g = g.copy()

    # Tipo de empate segun cuantas carreras distintas hay en el grupo
    if "escuela" in g.columns:
        n_escuelas = grupos["escuela"].nunique()
        etiquetas = {}
        for valor, n in n_escuelas.items():
            etiquetas[valor] = EMP_DIFERENTES if n > 1 else EMP_MISMA
        g["Tipo de empate"] = g["_p"].map(etiquetas).fillna("")
    else:
        g["Tipo de empate"] = ""

    ordenadas = [c for c in cols_salida if c in g.columns]
    g = g[ordenadas]

    criterio_orden = ["puntaje"]
    ascendente = [False]
    if "escuela" in g.columns:
        criterio_orden.append("escuela")
        ascendente.append(True)

    return g.sort_values(criterio_orden, ascending=ascendente).reset_index(drop=True)


def resumen_empates(tabla: pd.DataFrame) -> dict:
    """
    Resumen del reporte de empates, util para captions e informes.

    Devuelve un diccionario con:
      total, entre_carreras, misma_carrera, grupos, puntajes_distintos
    """
    vacio = {"total": 0, "entre_carreras": 0, "misma_carrera": 0,
             "grupos": 0, "puntajes_distintos": 0}
    if tabla is None or tabla.empty:
        return vacio

    total = int(len(tabla))
    if "Tipo de empate" in tabla.columns:
        entre = int((tabla["Tipo de empate"] == EMP_DIFERENTES).sum())
        misma = int((tabla["Tipo de empate"] == EMP_MISMA).sum())
    else:
        entre, misma = 0, 0

    p = pd.to_numeric(tabla["puntaje"], errors="coerce").round(
        REGLAS["decimales_empate"])
    distintos = int(p.nunique())

    return {"total": total, "entre_carreras": entre, "misma_carrera": misma,
            "grupos": distintos, "puntajes_distintos": distintos}


# ============================================================ resumenes
def resumen_categorias(df: pd.DataFrame, col_cat: str) -> pd.DataFrame:
    """Frecuencias y porcentajes por categoria (incluye frecuencia 0)."""
    conteo = df[col_cat].astype(str).value_counts()
    total = int(conteo.sum())
    filas = []
    for c in CATEGORIAS:
        n = int(conteo.get(c, 0))
        porcentaje = round(n / total * 100, 2) if total else 0.0
        filas.append({"Categoría": c, "Frecuencia": n, "Porcentaje": porcentaje})
    return pd.DataFrame(filas)


def prueba_chi2(df: pd.DataFrame, col_cat: str,
                col_grupo: str = "escuela") -> dict | None:
    """Prueba de independencia chi-cuadrado entre categoria y escuela."""
    if col_grupo not in df.columns or df[col_grupo].nunique() < 2:
        return None

    ct = pd.crosstab(df[col_grupo], df[col_cat].astype(str))
    ct = ct.loc[:, ct.sum(axis=0) > 0]
    if ct.shape[0] < 2 or ct.shape[1] < 2:
        return None

    chi2, p, gl, esperadas = stats.chi2_contingency(ct)
    celdas_bajas = int((esperadas < 5).sum())
    metodo = "Chi-cuadrado de Pearson"
    if celdas_bajas:
        metodo = ("Chi-cuadrado con celdas de frecuencia esperada < 5: "
                  "interprete el p-valor con cautela")

    return {"metodo": metodo,
            "chi2": round(float(chi2), 3),
            "gl": int(gl),
            "p": float(p),
            "significativo": bool(p < 0.05),
            "celdas_esperadas_bajas": celdas_bajas,
            "tabla": ct}


def panel_balanceado(df1=None, df2=None, df3=None) -> pd.DataFrame:
    """Postulantes presentes en todos los sumativos cargados (por carnet)."""
    dfs = [(i, d) for i, d in enumerate((df1, df2, df3), start=1)
           if d is not None and len(d)]
    if len(dfs) < 2:
        return pd.DataFrame()

    i0, d0 = dfs[0]
    panel = d0[["carnet", "puntaje"]].rename(columns={"puntaje": "p" + str(i0)})
    for i, d in dfs[1:]:
        otro = d[["carnet", "puntaje"]].rename(columns={"puntaje": "p" + str(i)})
        panel = panel.merge(otro, on="carnet", how="inner")
    return panel.dropna().reset_index(drop=True)


def estadistica_general(df1=None, df2=None, df3=None) -> dict:
    """KPIs del Sumativo I y pruebas de medidas repetidas / correlacion."""
    out: dict = {}

    if df1 is not None and len(df1):
        p = pd.to_numeric(df1["puntaje"], errors="coerce")
        if p.notna().any():
            top = df1.loc[p.idxmax()]
            maximo = float(p.max())
            desv = float(p.std()) if p.notna().sum() > 1 else 0.0
            out["S1"] = {
                "maximo": maximo,
                "minimo": float(p.min()),
                "top_nombre": top["nombre"],
                "top_carnet": top["carnet"],
                "top_escuela": top["escuela"],
                "logro_max": round(maximo / MAX_PJE * 100, 2),
                "n_empate_max": int((p.round(3) == round(maximo, 3)).sum()),
                "media": round(float(p.mean()), 3),
                "mediana": round(float(p.median()), 3),
                "desv": round(desv, 3),
                "n": int(p.notna().sum()),
            }
            out["max_min_escuela"] = (
                df1.assign(_p=p).groupby("escuela")["_p"]
                   .agg(maximo="max", minimo="min", n="count").reset_index()
                   .sort_values("maximo", ascending=False))

    panel = panel_balanceado(df1, df2, df3)
    out["panel_n"] = int(len(panel))

    if len(panel) >= 10 and {"p1", "p2", "p3"} <= set(panel.columns):
        try:
            st_, pv = stats.friedmanchisquare(
                panel["p1"], panel["p2"], panel["p3"])
            out["friedman"] = {"stat": round(float(st_), 3),
                               "p": float(pv),
                               "n": int(len(panel)),
                               "significativo": bool(pv < 0.05)}
        except ValueError:
            pass

    for a, b_, clave in ((1, 2, "spearman_12"), (2, 3, "spearman_23")):
        ca, cb = "p" + str(a), "p" + str(b_)
        if {ca, cb} <= set(panel.columns) and len(panel) >= 5:
            rho, pv = stats.spearmanr(panel[ca], panel[cb])
            if np.isfinite(rho):
                out[clave] = {"rho": round(float(rho), 4),
                              "p": float(pv),
                              "n": int(len(panel))}
    return out


def disparados(df: pd.DataFrame, col_cat: str, col_delta: str,
               col_regla: str) -> pd.DataFrame:
    """Postulantes que SUBIERON en forma desproporcionada, por magnitud."""
    d = df[df[col_cat].astype(str) == CAT_SUB_DES].copy()
    if d.empty:
        return d

    d["Percentil del salto"] = (d[col_delta].abs().rank(pct=True) * 100).round(1)
    d["Auditoría"] = _serie(
        np.where(d["Percentil del salto"] >= 99,
                 "Revisar integridad del registro (P99)", ""), d.index)
    return d.sort_values(col_delta, ascending=False).reset_index(drop=True)
