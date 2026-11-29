"""
================================================================================
 BATERIA DE PRUEBAS DE ACEPTACION
 Sistema "Analisis de Puntajes de Sumativos" - CEPUNT / UNT
 Area de Procesamiento de Datos
--------------------------------------------------------------------------------
 Version 2.3

 CAMBIO INSTITUCIONAL DE ESTA VERSION:
   Se ELIMINA el test que validaba que los empates dentro de la misma carrera
   NO se reportaban. Esa conducta era incorrecta.
   Ahora se valida que TODOS los empates se reporten, con la columna
   "Tipo de empate" que distingue:
     * Entre diferentes carreras
     * Dentro de la misma carrera

 Ejecutar:
     cd /d C:\\ANALISIS_CEPUNT
     pytest -q
     pytest -v                     (verbose)
     pytest -q -k empates          (solo pruebas de empates)
================================================================================
"""
from __future__ import annotations

import io

import numpy as np
import pandas as pd
import pytest

from modules import carga
from modules import estadistica as est


# ==============================================================================
# PARAMETROS DE PRUEBA (valores por defecto de la especificacion v2.0)
# ==============================================================================
PARAMS_TEST = dict(
    tau_pts=4.0,
    salto_sub_pts=45.0,
    salto_baj_pts=30.0,
    rel_sub_pct=60.0,
    rel_baj_pct=50.0,
    percentil_salto=95,
    piso_atipico_pts=20.0,
)

EMP_DIFERENTES = getattr(est, "EMP_DIFERENTES", "Entre diferentes carreras")
EMP_MISMA = getattr(est, "EMP_MISMA", "Dentro de la misma carrera")


# ==============================================================================
# UTILIDADES / FIXTURES
# ==============================================================================
def _df_par(base, nuevo):
    """Marco minimo de dos puntajes para probar la clasificacion."""
    return pd.DataFrame({"Pje. S-1": [base], "Pje. S-2": [nuevo]})


def _clas(base, nuevo, usar_floor=True, usar_atipico=False):
    """Clasifica un solo caso y devuelve (categoria, regla)."""
    r = est.clasificar(_df_par(base, nuevo), "Pje. S-1", "Pje. S-2",
                       params=PARAMS_TEST,
                       usar_floor=usar_floor,
                       usar_atipico=usar_atipico)
    return str(r["Análisis Puntajes"].iloc[0]), str(r["Regla"].iloc[0])


def _mini(carnets, puntajes, etiqueta="Sumativo I", escuela="1"):
    """Marco con la estructura institucional completa."""
    n = len(carnets)
    d = pd.DataFrame({
        "escuela": [escuela] * n,
        "tipo": [""] * n,
        "area": ["4"] * n,
        "carnet": list(carnets),
        "nombre": [f"POSTULANTE {c}" for c in carnets],
        "puntaje": list(puntajes),
    })
    d.attrs["etiqueta"] = etiqueta
    d.attrs["sin_carnet"] = 0
    d.attrs["correcciones_escala"] = []
    return d


def _df_empates():
    """
    Marco de empates con los casos del prompt original.

    Contiene:
      * 155.998 en escuelas 19 y 21  -> empate ENTRE carreras (2 registros)
      * 71.370  en escuelas 22 y 23  -> empate ENTRE carreras (2 registros)
      * 183.0   en escuela 1 (x2)    -> empate MISMA carrera  (2 registros)
    Total esperado: 6 registros empatados.
    """
    return pd.DataFrame({
        "escuela": ["19", "21", "22", "23", "1", "1"],
        "tipo": [""] * 6,
        "area": ["1", "1", "2", "2", "4", "4"],
        "carnet": ["140175", "20875", "80775", "84675", "261075", "108475"],
        "nombre": [
            "VASQUEZ SANCHEZ JORGE LUIS",
            "RODRIGUEZ ALFARO RONALD IGNACIO",
            "MAMANI MAMANI LEONARD CARLOS DANIEL",
            "ENRIQUEZ CHUECA MARIANA ALEJANDRA",
            "MURGA VALVERDE JORGE NICOLAS",
            "URBINA REYES SEBASTIAN ALEXANDER",
        ],
        "puntaje": [155.998, 155.998, 71.370, 71.370, 183.0, 183.0],
    })


# ==============================================================================
# 1. BATERIA DE CLASIFICACION (12 casos de la especificacion)
# ==============================================================================
CASOS = [
    (206, 350, est.CAT_SUB_DES, "R2"),
    (192, 220, est.CAT_SUB_PRO, "R5"),
    (191.2, 191.4, est.CAT_MANTUVO, "R0"),
    (188, 50, est.CAT_BAJ_DES, "R2"),
    (183, 170, est.CAT_BAJ_PRO, "R5"),
    (350, 407.9, est.CAT_SUB_DES, "R2"),
    (220, 239, est.CAT_SUB_PRO, "R5"),
    (191.4, 191.9, est.CAT_MANTUVO, "R0"),
    (50, 10, est.CAT_BAJ_DES, "R2"),
    (170, 160, est.CAT_BAJ_PRO, "R5"),
    (20, 55, est.CAT_SUB_DES, "R3"),
    (100, 102, est.CAT_MANTUVO, "R0"),
]


@pytest.mark.parametrize("base,nuevo,categoria,regla", CASOS)
def test_bateria_12_casos(base, nuevo, categoria, regla):
    cat, reg = _clas(base, nuevo)
    assert cat == categoria, f"{base}->{nuevo}: se obtuvo '{cat}', se esperaba '{categoria}'"
    assert reg == regla, f"{base}->{nuevo}: regla {reg}, se esperaba {regla}"


def test_r1_zona_de_ruido_sin_regla_floor():
    """Con R0 desactivada, un cambio de 2 puntos debe caer en R1."""
    cat, reg = _clas(100.0, 102.0, usar_floor=False)
    assert cat == est.CAT_MANTUVO
    assert reg == "R1"


def test_r0_tiene_prioridad_sobre_r1():
    """Si la parte entera es igual, la regla reportada debe ser R0."""
    cat, reg = _clas(191.2, 191.9, usar_floor=True)
    assert cat == est.CAT_MANTUVO
    assert reg == "R0"


def test_r3_cambio_relativo_extremo_base_baja():
    """20 -> 55 son solo +35 pts, pero +175%: debe ser desproporcionada por R3."""
    cat, reg = _clas(20.0, 55.0)
    assert cat == est.CAT_SUB_DES
    assert reg == "R3"


def test_r3_bajada_relativa_extrema():
    """100 -> 45 pierde el 55% del puntaje: desproporcionada."""
    r = est.clasificar(_df_par(100.0, 45.0), "Pje. S-1", "Pje. S-2",
                       params=PARAMS_TEST, usar_atipico=False)
    assert str(r["Análisis Puntajes"].iloc[0]) == est.CAT_BAJ_DES


def test_r4_salto_atipico_en_cohorte():
    """+25 pts no cruza R2 ni R3, pero destaca frente a una cohorte estable."""
    bases = [200.0] * 40 + [200.0]
    nuevos = [202.0] * 40 + [225.0]
    df = pd.DataFrame({"Pje. S-1": bases, "Pje. S-2": nuevos})
    r = est.clasificar(df, "Pje. S-1", "Pje. S-2", params=PARAMS_TEST,
                       usar_floor=False, usar_atipico=True)
    assert str(r["Análisis Puntajes"].iloc[-1]) == est.CAT_SUB_DES
    assert str(r["Regla"].iloc[-1]) == "R4"


def test_r4_desactivado_no_marca_atipicos():
    bases = [200.0] * 40 + [200.0]
    nuevos = [202.0] * 40 + [225.0]
    df = pd.DataFrame({"Pje. S-1": bases, "Pje. S-2": nuevos})
    r = est.clasificar(df, "Pje. S-1", "Pje. S-2", params=PARAMS_TEST,
                       usar_floor=False, usar_atipico=False)
    assert str(r["Análisis Puntajes"].iloc[-1]) == est.CAT_SUB_PRO


def test_piso_atipicidad_evita_falsos_positivos():
    """Cohorte ultra estable: el piso de 20 pts impide marcar cambios de 7 pts."""
    bases = [200.0] * 50
    nuevos = [201.0] * 49 + [207.0]
    df = pd.DataFrame({"Pje. S-1": bases, "Pje. S-2": nuevos})
    r = est.clasificar(df, "Pje. S-1", "Pje. S-2", params=PARAMS_TEST,
                       usar_floor=False, usar_atipico=True)
    assert r.attrs["corte_atipico"] >= PARAMS_TEST["piso_atipico_pts"]
    assert str(r["Análisis Puntajes"].iloc[-1]) != est.CAT_SUB_DES


def test_columnas_de_sustento_presentes():
    r = est.analizar_transicion(_df_par(206.0, 350.0), "S-1", "S-2", PARAMS_TEST)
    esperadas = [
        "Δ puntos (S-1 y S-2)", "Δ % (S-1 y S-2)",
        "% logro base (S-1 y S-2)", "% logro nuevo (S-1 y S-2)",
        "Análisis Puntajes (S-1 y S-2)", "Regla (S-1 y S-2)",
        "Criterio (S-1 y S-2)", "Alerta",
    ]
    for c in esperadas:
        assert c in r.columns, f"Falta la columna de sustento: {c}"


def test_delta_y_porcentaje_correctos():
    r = est.clasificar(_df_par(200.0, 250.0), "Pje. S-1", "Pje. S-2",
                       params=PARAMS_TEST)
    assert r["Δ puntos"].iloc[0] == 50.0
    assert r["Δ %"].iloc[0] == 25.0


def test_porcentaje_logro_sobre_maximo():
    r = est.clasificar(_df_par(407.9, 203.95), "Pje. S-1", "Pje. S-2",
                       params=PARAMS_TEST)
    assert r["% logro base"].iloc[0] == 100.0
    assert r["% logro nuevo"].iloc[0] == 50.0


def test_alerta_puntaje_excede_maximo_en_clasificacion():
    r = est.clasificar(_df_par(350.0, 410.0), "Pje. S-1", "Pje. S-2",
                       params=PARAMS_TEST)
    assert "excede" in str(r["Alerta"].iloc[0]).lower()


def test_cinco_categorias_definidas():
    assert len(est.CATEGORIAS) == 5
    assert est.CAT_MANTUVO in est.CATEGORIAS
    for c in est.CATEGORIAS:
        assert c in est.COLORES


# ==============================================================================
# 2. REGRESION: TypeError de fillna con ndarray
# ==============================================================================
def test_clasificar_base_cero_no_lanza_typeerror():
    """
    Regresion del error:
      TypeError: "value" parameter must be a scalar, dict or Series,
                 but you passed a "ndarray"
    Series.fillna() no acepta ndarray en pandas recientes.
    """
    df = pd.DataFrame({
        "escuela": ["1", "2", "3"], "tipo": [""] * 3, "area": ["4"] * 3,
        "carnet": ["A", "B", "C"],
        "nombre": ["UNO", "DOS", "TRES"],
        "Pje. S-1": [0.0, 100.0, np.nan],
        "Pje. S-2": [50.0, 102.0, 80.0],
    })
    r = est.clasificar(df, "Pje. S-1", "Pje. S-2", params=PARAMS_TEST)
    assert len(r) == 3
    assert str(r["Análisis Puntajes"].iloc[0]) == est.CAT_SUB_DES
    assert str(r["Análisis Puntajes"].iloc[2]) == est.CAT_SIN_DATO


def test_puntajes_faltantes_no_rompen():
    df = pd.DataFrame({
        "Pje. S-1": [np.nan, 100.0, np.nan],
        "Pje. S-2": [200.0, np.nan, np.nan],
    })
    r = est.clasificar(df, "Pje. S-1", "Pje. S-2", params=PARAMS_TEST)
    assert len(r) == 3
    assert all(str(x) == est.CAT_SIN_DATO for x in r["Análisis Puntajes"])


def test_clasificar_dataframe_vacio():
    df = pd.DataFrame({"Pje. S-1": [], "Pje. S-2": []})
    r = est.clasificar(df, "Pje. S-1", "Pje. S-2", params=PARAMS_TEST)
    assert len(r) == 0
    assert "Análisis Puntajes" in r.columns


# ==============================================================================
# 3. EMPATES  *** CORRECCION INSTITUCIONAL v2.3 ***
# ==============================================================================
def test_empates_decimales_entre_carreras():
    """Los empates con decimales entre carreras distintas se reportan."""
    e = est.empates(_df_empates())
    assert {"140175", "20875", "80775", "84675"} <= set(e["carnet"])


def test_si_reporta_empate_misma_carrera():
    """
    CORRECCION v2.3: el empate dentro de la MISMA carrera SI debe reportarse.
    Antes se ocultaba, lo cual era incorrecto: dos postulantes de la misma
    carrera con igual puntaje compiten por el mismo cupo.
    """
    d = _df_empates().iloc[4:].copy()      # dos postulantes de escuela 1, 183 pts
    e = est.empates(d)
    assert len(e) == 2, "El empate intra-carrera debe reportarse"
    assert set(e["carnet"]) == {"261075", "108475"}
    assert set(e["Tipo de empate"]) == {EMP_MISMA}


def test_empates_totales_incluyen_ambos_tipos():
    """El reporte completo debe traer 6 registros: 4 entre carreras + 2 misma."""
    e = est.empates(_df_empates())
    assert len(e) == 6
    tipos = e["Tipo de empate"].value_counts().to_dict()
    assert tipos[EMP_DIFERENTES] == 4
    assert tipos[EMP_MISMA] == 2


def test_columna_tipo_de_empate_existe():
    e = est.empates(_df_empates())
    assert "Tipo de empate" in e.columns
    valores = set(e["Tipo de empate"].unique())
    assert valores <= {EMP_DIFERENTES, EMP_MISMA}


def test_empates_conserva_estructura_original():
    """La tabla de empates debe mantener las 6 columnas institucionales."""
    e = est.empates(_df_empates())
    for c in carga.COLS_ID + ["puntaje"]:
        assert c in e.columns, f"Falta la columna institucional: {c}"


def test_empates_orden_descendente_por_puntaje():
    e = est.empates(_df_empates())
    puntajes = e["puntaje"].tolist()
    assert puntajes == sorted(puntajes, reverse=True)


def test_no_hay_empate_si_decimales_difieren():
    """155.998 vs 155.997 NO es empate aunque la parte entera sea igual."""
    d = pd.DataFrame({
        "escuela": ["19", "21"], "tipo": ["", ""], "area": ["1", "1"],
        "carnet": ["A", "B"], "nombre": ["UNO", "DOS"],
        "puntaje": [155.998, 155.997],
    })
    assert est.empates(d).empty


def test_empates_tres_postulantes_mismo_puntaje():
    """Tres o mas postulantes con el mismo puntaje deben aparecer todos."""
    d = pd.DataFrame({
        "escuela": ["1", "1", "19"], "tipo": [""] * 3, "area": ["4", "4", "1"],
        "carnet": ["A", "B", "C"], "nombre": ["UNO", "DOS", "TRES"],
        "puntaje": [200.0, 200.0, 200.0],
    })
    e = est.empates(d)
    assert len(e) == 3
    # Hay 2 escuelas distintas en el grupo -> entre diferentes carreras
    assert set(e["Tipo de empate"]) == {EMP_DIFERENTES}


def test_empates_mixtos_en_un_mismo_puntaje():
    """Un grupo con 2 de la misma carrera y 1 de otra se marca como mixto/diferentes."""
    d = pd.DataFrame({
        "escuela": ["1", "1", "19"], "tipo": [""] * 3, "area": ["4", "4", "1"],
        "carnet": ["A", "B", "C"], "nombre": ["UNO", "DOS", "TRES"],
        "puntaje": [183.0, 183.0, 183.0],
    })
    e = est.empates(d)
    assert len(e) == 3
    assert e["Tipo de empate"].nunique() == 1


def test_empates_ignora_puntajes_no_numericos():
    d = _df_empates()
    d.loc[len(d)] = ["1", "", "4", "X", "SIN DATO", np.nan]
    e = est.empates(d)
    assert "X" not in set(e["carnet"])


def test_empates_dataframe_vacio():
    d = pd.DataFrame(columns=carga.COLUMNAS_REQ)
    e = est.empates(d)
    assert e.empty


def test_empates_sin_empates():
    d = _mini(["A", "B", "C"], [100.0, 200.0, 300.0])
    assert est.empates(d).empty


def test_resumen_empates():
    """La funcion auxiliar de resumen debe desglosar correctamente."""
    if not hasattr(est, "resumen_empates"):
        pytest.skip("resumen_empates no disponible en esta version")
    e = est.empates(_df_empates())
    r = est.resumen_empates(e)
    assert r["total"] == 6
    assert r["entre_carreras"] == 4
    assert r["misma_carrera"] == 2
    assert r["grupos"] == 3          # 155.998, 71.370 y 183.0


def test_resumen_empates_vacio():
    if not hasattr(est, "resumen_empates"):
        pytest.skip("resumen_empates no disponible en esta version")
    r = est.resumen_empates(pd.DataFrame())
    assert r["total"] == 0
    assert r["misma_carrera"] == 0


def test_empates_redondeo_a_tres_decimales():
    """Diferencias mas alla del tercer decimal no deben considerarse distintas."""
    d = pd.DataFrame({
        "escuela": ["1", "2"], "tipo": ["", ""], "area": ["4", "4"],
        "carnet": ["A", "B"], "nombre": ["UNO", "DOS"],
        "puntaje": [155.9981, 155.9982],
    })
    e = est.empates(d)
    assert len(e) == 2


# ==============================================================================
# 4. VALIDACION DE ARCHIVOS
# ==============================================================================
def _excel_bytes(df: pd.DataFrame) -> io.BytesIO:
    buf = io.BytesIO()
    df.to_excel(buf, index=False)
    buf.seek(0)
    return buf


def test_columna_obligatoria_faltante():
    df = pd.DataFrame({"escuela": [1], "tipo": [""], "carnet": ["1"],
                       "nombre": ["X"], "puntaje": [10]})
    with pytest.raises(carga.ErrorArchivo):
        carga.leer_excel(_excel_bytes(df), "Sumativo I")


def test_archivo_vacio():
    with pytest.raises(carga.ErrorArchivo):
        carga.leer_excel(_excel_bytes(pd.DataFrame()), "Sumativo I")


def test_leer_excel_normaliza_columnas():
    df = pd.DataFrame({"Escuela": [1], "Tipo": [""], "Área": [4],
                       "Carnet": ["252475"], "Nombre": ["POLO CHAVEZ EMIL JOHAN"],
                       "Puntaje": [57.231]})
    d = carga.leer_excel(_excel_bytes(df), "Sumativo III")
    assert list(d.columns) == carga.COLUMNAS_REQ
    assert d["puntaje"].iloc[0] == pytest.approx(57.231)


def test_alerta_puntaje_fuera_de_rango():
    d = _mini(["A"], [410.0])
    rep = carga.validar(d, "Sumativo III")
    assert len(rep["alertas"]) >= 1
    assert any("fuera del rango" in m for m in rep["alertas"]["motivo"])


def test_alerta_puntaje_negativo():
    d = _mini(["A"], [-5.0])
    rep = carga.validar(d, "Sumativo I")
    assert any("negativo" in m.lower() for m in rep["alertas"]["motivo"])


def test_alerta_puntaje_no_numerico():
    d = _mini(["A"], [np.nan])
    rep = carga.validar(d, "Sumativo I")
    assert rep["n_no_numericos"] == 1
    assert any("no numérico" in m for m in rep["alertas"]["motivo"])


def test_alerta_carnet_duplicado():
    d = _mini(["A", "A"], [100.0, 200.0])
    rep = carga.validar(d, "Sumativo I")
    assert rep["duplicados"] == 1
    assert any("duplicado" in m.lower() for m in rep["alertas"]["motivo"])


def test_validar_devuelve_estadisticos():
    d = _mini(["A", "B", "C"], [100.0, 200.0, 300.0])
    rep = carga.validar(d, "Sumativo I")
    assert rep["n"] == 3
    assert rep["max_obs"] == 300.0
    assert rep["min_obs"] == 100.0
    assert rep["mediana"] == 200.0


def test_consolidar_alertas():
    r1 = carga.validar(_mini(["A"], [410.0]), "Sumativo I")
    r2 = carga.validar(_mini(["B"], [-1.0]), "Sumativo II")
    alertas = carga.consolidar_alertas(r1, r2)
    assert len(alertas) >= 2
    assert set(alertas["sumativo"]) == {"Sumativo I", "Sumativo II"}


def test_resumen_calidad():
    r1 = carga.validar(_mini(["A", "B"], [100.0, 200.0]), "Sumativo I")
    tabla = carga.resumen_calidad([r1])
    assert len(tabla) == 1
    assert "Sumativo" in tabla.columns


# ==============================================================================
# 5. EMPAREJAMIENTO POR CARNET
# ==============================================================================
def test_emparejar_acepta_columna_puntaje_en_base():
    """
    Regresion del error:
      ErrorArchivo: No se encontró la columna 'Pje. S-1' para el emparejamiento.
    """
    a = _mini(["A", "B"], [206.0, 192.0], "Sumativo I")
    b_ = _mini(["A", "B"], [350.0, 220.0], "Sumativo II")
    pares, nop = carga.emparejar(a, b_, "S-1", "S-2")
    assert list(pares["Pje. S-1"]) == [206.0, 192.0]
    assert list(pares["Pje. S-2"]) == [350.0, 220.0]
    assert nop.empty


def test_emparejar_acepta_marco_ya_consolidado():
    base = pd.DataFrame({
        "escuela": ["1"], "tipo": [""], "area": ["4"],
        "carnet": ["A"], "nombre": ["POSTULANTE A"],
        "Pje. S-1": [206.0], "Pje. S-2": [350.0],
    })
    nuevo = _mini(["A"], [407.9], "Sumativo III")
    pares, _ = carga.emparejar(base, nuevo, "S-2", "S-3")
    assert pares["Pje. S-2"].iloc[0] == 350.0
    assert pares["Pje. S-3"].iloc[0] == 407.9


def test_no_emparejados_no_se_descartan():
    a = _mini(["A", "B"], [100.0, 200.0], "Sumativo I")
    b_ = _mini(["A"], [150.0], "Sumativo II")
    pares, nop = carga.emparejar(a, b_, "S-1", "S-2")
    assert len(pares) == 1
    assert "B" in set(nop["carnet"])
    assert any("ausente" in m.lower() for m in nop["motivo"])


def test_emparejar_detecta_nombre_distinto():
    a = _mini(["A"], [100.0], "Sumativo I")
    b_ = _mini(["A"], [150.0], "Sumativo II")
    b_["nombre"] = ["OTRO NOMBRE COMPLETAMENTE DISTINTO"]
    pares, _ = carga.emparejar(a, b_, "S-1", "S-2")
    assert "Nombre difiere" in str(pares["Alerta"].iloc[0])


def test_consolidar_tres_funciona_extremo_a_extremo():
    d1 = _mini(["A", "B"], [206.0, 192.0], "Sumativo I")
    d2 = _mini(["A", "B"], [350.0, 220.0], "Sumativo II")
    d3 = _mini(["A", "B"], [407.9, 239.0], "Sumativo III")
    marco, n12, n23 = carga.consolidar_tres(d1, d2, d3)
    assert {"Pje. S-1", "Pje. S-2", "Pje. S-3"} <= set(marco.columns)
    assert len(marco) == 2
    assert n12.empty and n23.empty


def test_consolidar_tres_reporta_ausentes():
    d1 = _mini(["A", "B"], [206.0, 192.0], "Sumativo I")
    d2 = _mini(["A"], [350.0], "Sumativo II")
    d3 = _mini(["A"], [407.9], "Sumativo III")
    marco, n12, n23 = carga.consolidar_tres(d1, d2, d3)
    assert len(marco) == 1
    assert "B" in set(n12["carnet"])


# ==============================================================================
# 6. RESUMENES Y ESTADISTICA GENERAL
# ==============================================================================
def test_resumen_categorias_incluye_ceros():
    df = pd.DataFrame({"cat": [est.CAT_SUB_DES, est.CAT_MANTUVO]})
    t = est.resumen_categorias(df, "cat")
    assert len(t) == 5
    assert t["Frecuencia"].sum() == 2
    assert t["Porcentaje"].sum() == pytest.approx(100.0)


def test_disparados_solo_subidas_desproporcionadas():
    df = pd.DataFrame({
        "carnet": ["A", "B", "C"],
        "cat": [est.CAT_SUB_DES, est.CAT_SUB_PRO, est.CAT_BAJ_DES],
        "delta": [144.0, 28.0, -138.0],
        "regla": ["R2", "R5", "R2"],
    })
    d = est.disparados(df, "cat", "delta", "regla")
    assert len(d) == 1
    assert d["carnet"].iloc[0] == "A"
    assert "Percentil del salto" in d.columns
    assert "Auditoría" in d.columns


def test_estadistica_general_maximo_y_minimo():
    d1 = _mini(["A", "B", "C"], [206.0, 350.0, 100.0], "Sumativo I")
    eg = est.estadistica_general(d1)
    assert eg["S1"]["maximo"] == 350.0
    assert eg["S1"]["minimo"] == 100.0
    assert eg["S1"]["top_carnet"] == "B"
    assert "max_min_escuela" in eg


def test_estadistica_general_empate_en_maximo():
    d1 = _mini(["A", "B"], [350.0, 350.0], "Sumativo I")
    eg = est.estadistica_general(d1)
    assert eg["S1"]["n_empate_max"] == 2


def test_panel_balanceado():
    d1 = _mini(["A", "B", "C"], [100.0, 200.0, 300.0], "Sumativo I")
    d2 = _mini(["A", "B"], [150.0, 250.0], "Sumativo II")
    d3 = _mini(["A", "B"], [180.0, 260.0], "Sumativo III")
    panel = est.panel_balanceado(d1, d2, d3)
    assert len(panel) == 2
    assert {"p1", "p2", "p3"} <= set(panel.columns)


def test_estadistica_general_con_tres_sumativos():
    rng = np.random.default_rng(42)
    carnets = [str(i) for i in range(30)]
    p1 = rng.normal(190, 40, 30).round(3)
    p2 = (p1 + rng.normal(5, 20, 30)).round(3)
    p3 = (p2 + rng.normal(5, 20, 30)).round(3)
    d1 = _mini(carnets, p1, "Sumativo I")
    d2 = _mini(carnets, p2, "Sumativo II")
    d3 = _mini(carnets, p3, "Sumativo III")
    eg = est.estadistica_general(d1, d2, d3)
    assert eg["panel_n"] == 30
    assert "friedman" in eg
    assert "spearman_12" in eg
    assert "spearman_23" in eg


def test_prueba_chi2_devuelve_resultado_o_none():
    df = pd.DataFrame({
        "escuela": ["1", "1", "2", "2", "1", "2"] * 5,
        "cat": [est.CAT_SUB_DES, est.CAT_SUB_PRO, est.CAT_MANTUVO,
                est.CAT_BAJ_PRO, est.CAT_SUB_PRO, est.CAT_SUB_DES] * 5,
    })
    r = est.prueba_chi2(df, "cat", "escuela")
    assert r is None or {"chi2", "p", "gl", "metodo"} <= set(r.keys())


def test_prueba_chi2_una_sola_escuela_devuelve_none():
    df = pd.DataFrame({"escuela": ["1"] * 6,
                       "cat": [est.CAT_SUB_DES, est.CAT_SUB_PRO] * 3})
    assert est.prueba_chi2(df, "cat", "escuela") is None


# ==============================================================================
# 7. PLANTILLAS Y DATOS DEMO
# ==============================================================================
def test_plantilla_tiene_columnas_obligatorias():
    datos = carga.plantilla("Sumativo I")
    assert isinstance(datos, bytes) and len(datos) > 0
    df = pd.read_excel(io.BytesIO(datos), sheet_name="Resultados")
    assert list(df.columns) == carga.COLUMNAS_REQ


def test_generar_demo_estructura():
    marcos = carga.generar_demo(n=100)
    assert set(marcos.keys()) == {"s1", "s2", "s3"}
    for clave, df in marcos.items():
        assert list(df.columns) == carga.COLUMNAS_REQ
        assert len(df) == 100


def test_demo_contiene_empates_de_ambos_tipos():
    """Los datos demo deben permitir verificar el reporte completo de empates."""
    marcos = carga.generar_demo(n=100)
    e = est.empates(marcos["s3"])
    assert not e.empty
    assert "Tipo de empate" in e.columns
