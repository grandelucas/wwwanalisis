"""Batería de aceptación de la especificación v2.0.  Ejecutar: pytest -q"""
import numpy as np
import pandas as pd
import pytest

from modules import carga
from modules import estadistica as est

PARAMS_TEST = dict(tau_pts=4.0, salto_sub_pts=45.0, salto_baj_pts=30.0,
                   rel_sub_pct=60.0, rel_baj_pct=50.0,
                   percentil_salto=95, piso_atipico_pts=20.0)


def _df(base, nuevo):
    return pd.DataFrame({"Pje. S-1": [base], "Pje. S-2": [nuevo]})


def _clas(base, nuevo):
    r = est.clasificar(_df(base, nuevo), "Pje. S-1", "Pje. S-2",
                       params=PARAMS_TEST, usar_atipico=False)
    return r["Análisis Puntajes"].iloc[0], r["Regla"].iloc[0]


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
    assert cat == categoria, f"{base}->{nuevo}: {cat} != {categoria}"
    assert reg == regla


def test_r1_sin_regla_floor():
    r = est.clasificar(_df(100.0, 102.0), "Pje. S-1", "Pje. S-2",
                       params=PARAMS_TEST, usar_floor=False, usar_atipico=False)
    assert r["Análisis Puntajes"].iloc[0] == est.CAT_MANTUVO
    assert r["Regla"].iloc[0] == "R1"


def test_r4_salto_atipico_en_cohorte():
    bases = [200.0] * 40 + [200.0]
    nuevos = [202.0] * 40 + [225.0]      # +25 pts, no cruza R2 ni R3
    df = pd.DataFrame({"Pje. S-1": bases, "Pje. S-2": nuevos})
    r = est.clasificar(df, "Pje. S-1", "Pje. S-2", params=PARAMS_TEST,
                       usar_floor=False, usar_atipico=True)
    assert r["Análisis Puntajes"].iloc[-1] == est.CAT_SUB_DES
    assert r["Regla"].iloc[-1] == "R4"


def _df_empates():
    return pd.DataFrame({
        "escuela": ["19", "21", "22", "23", "1", "1"],
        "tipo": [""] * 6, "area": ["1", "1", "2", "2", "4", "4"],
        "carnet": ["140175", "20875", "80775", "84675", "261075", "108475"],
        "nombre": ["VASQUEZ SANCHEZ JORGE LUIS", "RODRIGUEZ ALFARO RONALD IGNACIO",
                   "MAMANI MAMANI LEONARD CARLOS DANIEL",
                   "ENRIQUEZ CHUECA MARIANA ALEJANDRA",
                   "MURGA VALVERDE JORGE NICAS", "URBINA REYES SEBASTIAN ALEXANDER"],
        "puntaje": [155.998, 155.998, 71.370, 71.370, 183.0, 183.0],
    })


def test_empates_decimales_entre_carreras():
    e = est.empates(_df_empates())
    assert set(e["carnet"]) == {"140175", "20875", "80775", "84675"}


def test_no_reporta_empate_misma_escuela():
    d = _df_empates().iloc[4:].copy()
    assert est.empates(d).empty


def test_columna_obligatoria_faltante(tmp_path):
    import io
    buf = io.BytesIO()
    pd.DataFrame({"escuela": [1], "tipo": [""], "carnet": ["1"],
                  "nombre": ["X"], "puntaje": [10]}).to_excel(buf, index=False)
    buf.seek(0)
    with pytest.raises(carga.ErrorArchivo):
        carga.leer_excel(buf, "S-1")


def test_no_emparejados_no_se_descartan():
    a = pd.DataFrame({"escuela": ["1", "1"], "tipo": ["", ""], "area": ["4", "4"],
                      "carnet": ["A", "B"], "nombre": ["UNO", "DOS"],
                      "puntaje": [100.0, 200.0]})
    b = pd.DataFrame({"escuela": ["1"], "tipo": [""], "area": ["4"],
                      "carnet": ["A"], "nombre": ["UNO"], "puntaje": [150.0]})
    pares, nop = carga.emparejar(a, b)
    assert len(pares) == 1
    assert "B" in set(nop["carnet"])


def test_alerta_puntaje_fuera_de_rango():
    d = pd.DataFrame({"escuela": ["1"], "tipo": [""], "area": ["4"],
                      "carnet": ["A"], "nombre": ["UNO"], "puntaje": [410.0]})
    rep = carga.validar(d, "S-3")
    assert len(rep["alertas"]) == 1
    assert "fuera del rango" in rep["alertas"]["motivo"].iloc[0]