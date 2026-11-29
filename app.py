"""
================================================================================
 SISTEMA WEB "ANÁLISIS DE PUNTAJES DE SUMATIVOS"  ·  CEPUNT - UNT
 Universidad Nacional de Trujillo · Área de Procesamiento de Datos
--------------------------------------------------------------------------------
 Versión 2.3

 CAMBIO INSTITUCIONAL DE ESTA VERSIÓN:
   Los reportes de EMPATES ahora incluyen también los empates que ocurren
   DENTRO DE LA MISMA CARRERA, además de los empates entre carreras distintas.
   Ambos casos son relevantes para la adjudicación de vacantes; el empate
   intra-carrera es incluso más crítico porque los postulantes compiten por
   el mismo cupo. Se agrega la columna "Tipo de empate" y su filtro.

 Ejecutar:
     cd /d C:\\ANALISIS_CEPUNT
     streamlit run app.py

 Requisitos previos:
     pip install -r requirements.txt
     python scripts\\crear_usuario.py --usuario admin --nombre "SU NOMBRE"

 Menú SUMATIVOS:
     1. Resultados Sumativo I
     2. Resultados Sumativo I y II
     3. Resultados Sumativos I, II y III
     4. Estadística General
================================================================================
"""
from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from modules import auth, carga, estadistica as est, reportes, visualizacion as viz
from modules.configuracion import INST, MAX_PJE, N_PREGUNTAS, UMBRALES, ruta_logo

# ============================================================== configuración
st.set_page_config(
    page_title="Análisis de Sumativos CEPUNT - UNT",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

_RUTA_CSS = ruta_logo().parent / "assets" / "style.css"
if _RUTA_CSS.exists():
    st.markdown(f"<style>{_RUTA_CSS.read_text(encoding='utf-8')}</style>",
                unsafe_allow_html=True)

# CSS del encabezado: evita que el logo institucional se recorte
st.markdown(
    """
    <style>
        .header-logo-wrap {
            display: flex;
            align-items: center;
            justify-content: center;
            width: 96px;
            min-width: 96px;
        }
        .header-logo-wrap img,
        .header-logo-wrap [data-testid="stImage"] {
            width: 100% !important;
            height: auto !important;
            object-fit: contain !important;
        }
        .app-header-txt h1 {
            color: #1a237e; font-size: 1.32rem; font-weight: 800;
            margin: 0; letter-spacing: .5px;
        }
        .app-header-txt p { color: #444; font-size: 1rem; margin: .15rem 0 0 0; }
    </style>
    """,
    unsafe_allow_html=True,
)

OPCIONES = [
    "Resultados Sumativo I",
    "Resultados Sumativo I y II",
    "Resultados Sumativos I, II y III",
    "Estadística General",
]

COLS_ID = carga.COLS_ID
ARCHIVOS = [("s1", "Sumativo I"), ("s2", "Sumativo II"), ("s3", "Sumativo III")]

# Etiquetas de tipo de empate (compatibles con estadistica.py v2.3)
EMP_DIFERENTES = getattr(est, "EMP_DIFERENTES", "Entre diferentes carreras")
EMP_MISMA = getattr(est, "EMP_MISMA", "Dentro de la misma carrera")


# ============================================================== utilidades UI
def titulo_seccion(texto: str) -> None:
    st.markdown(f'<div class="seccion-titulo">{texto}</div>', unsafe_allow_html=True)


def nota_tecnica(texto: str) -> None:
    st.markdown(f'<div class="nota-tecnica">{texto}</div>', unsafe_allow_html=True)


def tabla(df: pd.DataFrame, alto: int = 430, key: str | None = None) -> None:
    """
    Tabla interactiva: Streamlit permite ordenar ASC/DESC haciendo clic en
    cualquier encabezado, además de redimensionar columnas.
    """
    if df is None or df.empty:
        st.info("Sin registros para mostrar.")
        return
    visible = df.copy()
    for col in visible.columns:
        if isinstance(visible[col].dtype, pd.CategoricalDtype):
            visible[col] = visible[col].astype(str)
    st.dataframe(visible, use_container_width=True, height=alto,
                 hide_index=True, key=key)


def filtros(df: pd.DataFrame, col_cat: str | None, pref: str) -> pd.DataFrame:
    """Búsqueda por apellido/carnet + filtro por categoría + filtro por escuela."""
    c1, c2, c3 = st.columns([1.5, 1.5, 1])
    with c1:
        busq = st.text_input("🔍 Buscar por apellido o carnet", key=f"{pref}_busq")
    with c2:
        cats = (st.multiselect("Filtrar por categoría", est.CATEGORIAS,
                               key=f"{pref}_cat") if col_cat else [])
    with c3:
        escs = st.multiselect("Escuela", sorted(df["escuela"].astype(str).unique()),
                              key=f"{pref}_esc")
    vista = df
    if busq:
        m = (vista["nombre"].astype(str).str.contains(busq, case=False, na=False) |
             vista["carnet"].astype(str).str.contains(busq, case=False, na=False))
        vista = vista[m]
    if cats:
        vista = vista[vista[col_cat].astype(str).isin(cats)]
    if escs:
        vista = vista[vista["escuela"].astype(str).isin(escs)]
    st.caption(f"{len(vista)} de {len(df)} registros mostrados · "
               "haga clic en un encabezado para ordenar ascendente/descendente")
    return vista


def png(fig) -> bytes:
    """Renderiza el gráfico a PNG para incrustarlo en el PDF (requiere kaleido)."""
    try:
        return fig.to_image(format="png", scale=2)
    except Exception:                                            # noqa: BLE001
        return b""


def boton_excel(hojas: dict, params: dict, nombre: str, key: str) -> None:
    responsable = st.session_state[auth.SESSION_KEY]["nombre"]
    datos = reportes.exportar_excel(hojas, responsable, params)
    st.download_button(
        "📊 Exportar Excel", datos, nombre,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key=key, use_container_width=True)


# ============================================================== EMPATES (v2.3)
def conteo_empates(emp: pd.DataFrame) -> dict:
    """
    Resumen del reporte de empates. Usa est.resumen_empates si existe;
    si no, lo calcula localmente (compatibilidad hacia atrás).
    """
    if hasattr(est, "resumen_empates"):
        try:
            return est.resumen_empates(emp)
        except Exception:                                        # noqa: BLE001
            pass

    if emp is None or emp.empty:
        return {"total": 0, "entre_carreras": 0, "misma_carrera": 0,
                "grupos": 0, "puntajes_distintos": 0}

    if "Tipo de empate" in emp.columns:
        entre = int((emp["Tipo de empate"] == EMP_DIFERENTES).sum())
        misma = int((emp["Tipo de empate"] == EMP_MISMA).sum())
    else:
        entre, misma = 0, 0
    p = pd.to_numeric(emp["puntaje"], errors="coerce").round(3)
    return {"total": int(len(emp)), "entre_carreras": entre,
            "misma_carrera": misma, "grupos": int(p.nunique()),
            "puntajes_distintos": int(p.nunique())}


def caption_empates(emp: pd.DataFrame) -> None:
    """Muestra el desglose de empates por tipo."""
    r = conteo_empates(emp)
    st.caption(
        f"**{r['total']} registros empatados** · comparación con parte entera y decimal · "
        f"{r['entre_carreras']} entre diferentes carreras · "
        f"{r['misma_carrera']} dentro de la misma carrera · "
        f"{r['grupos']} puntajes distintos con empate"
    )
    if r["misma_carrera"]:
        st.markdown(
            '<div class="nota-tecnica">Se detectaron <b>'
            f'{r["misma_carrera"]} registros</b> empatados <b>dentro de la misma '
            'carrera</b>. Estos casos son especialmente relevantes porque los '
            'postulantes compiten exactamente por el mismo cupo.</div>',
            unsafe_allow_html=True)


def bloque_empates(df_fuente: pd.DataFrame, etiqueta_romana: str,
                   pref_key: str, alto: int = 320) -> pd.DataFrame:
    """
    Bloque completo de empates: título, conteo, filtro por tipo y tabla.
    Devuelve la tabla de empates generada (para exportación).
    """
    titulo_seccion(f"EMPATES EN PUNTAJE SUMATIVO {etiqueta_romana} (Todas las carreras)")
    emp = est.empates(df_fuente)

    if emp is None or emp.empty:
        st.success("No se registran empates de puntaje en este sumativo.")
        return emp if emp is not None else pd.DataFrame()

    caption_empates(emp)

    # Filtro por tipo de empate y por escuela
    if "Tipo de empate" in emp.columns:
        c1, c2 = st.columns([1.4, 1])
        with c1:
            tipos = st.multiselect(
                "Filtrar por tipo de empate",
                [EMP_DIFERENTES, EMP_MISMA],
                key=f"{pref_key}_tipo")
        with c2:
            escs = st.multiselect(
                "Escuela", sorted(emp["escuela"].astype(str).unique()),
                key=f"{pref_key}_esc")
        vista = emp
        if tipos:
            vista = vista[vista["Tipo de empate"].isin(tipos)]
        if escs:
            vista = vista[vista["escuela"].astype(str).isin(escs)]
        st.caption(f"{len(vista)} de {len(emp)} registros de empate mostrados")
        tabla(vista, alto, key=f"{pref_key}_tabla")
    else:
        tabla(emp, alto, key=f"{pref_key}_tabla")

    return emp


def hojas_empates(emp: pd.DataFrame, etiqueta_romana: str) -> dict:
    """Hojas de Excel relacionadas con empates, separadas por tipo."""
    if emp is None or emp.empty:
        return {f"Empates S-{etiqueta_romana}": pd.DataFrame()}

    hojas = {f"Empates S-{etiqueta_romana}": emp}
    if "Tipo de empate" in emp.columns:
        hojas["Empates misma carrera"] = emp[emp["Tipo de empate"] == EMP_MISMA]
        hojas["Empates entre carreras"] = emp[emp["Tipo de empate"] == EMP_DIFERENTES]
    return hojas


# ============================================================== sesión / datos
def guardar(clave: str, df: pd.DataFrame, rep: dict) -> None:
    st.session_state[f"df_{clave}"] = df
    st.session_state[f"rep_{clave}"] = rep


def obtener(etiqueta: str):
    clave = carga.CLAVES[etiqueta]
    return st.session_state.get(f"df_{clave}"), st.session_state.get(f"rep_{clave}")


def cargados() -> dict[str, pd.DataFrame]:
    return {k: st.session_state[f"df_{k}"] for k, _ in ARCHIVOS
            if st.session_state.get(f"df_{k}") is not None}


def widget_carga(etiqueta: str, clave: str):
    """Uploader + validación inmediata + persistencia en session_state."""
    archivo = st.file_uploader(f"Cargar Resultados {etiqueta}",
                               type=["xlsx"], key=f"up_{clave}")
    if archivo is not None:
        try:
            df = carga.leer_excel(archivo, etiqueta)
        except carga.ErrorArchivo as exc:
            st.error(str(exc))
            st.session_state.pop(f"df_{clave}", None)
            st.session_state.pop(f"rep_{clave}", None)
            return None
        rep = carga.validar(df, etiqueta)
        guardar(clave, df, rep)
        st.success(f"✔ {etiqueta}: {rep['n']} registros · "
                   f"{rep['escuelas']} escuelas")
        if len(rep["alertas"]):
            st.warning(f"{len(rep['alertas'])} observaciones de calidad de datos "
                       "(detalle en la hoja «Alertas» del Excel exportado).")
        return df

    existente = st.session_state.get(f"df_{clave}")
    if existente is not None:
        st.info(f"{etiqueta} ya cargado en esta sesión "
                f"({len(existente)} registros). Puede reemplazarlo subiendo otro archivo.")
    return existente


def panel_demo() -> None:
    """Carga de datos sintéticos para verificar el sistema sin archivos reales."""
    with st.sidebar.expander("🧪 Datos de demostración", expanded=False):
        st.caption("Genera 500 postulantes sintéticos en los 3 sumativos, "
                   "con empates y casos límite incluidos.")
        if st.button("Cargar datos de demostración", use_container_width=True):
            marcos = carga.generar_demo()
            for clave, df in marcos.items():
                guardar(clave, df, carga.validar(df, carga.ETIQUETAS[clave]))
            st.rerun()
        if st.button("Limpiar todos los archivos", use_container_width=True):
            for clave, _ in ARCHIVOS:
                st.session_state.pop(f"df_{clave}", None)
                st.session_state.pop(f"rep_{clave}", None)
            st.session_state.pop("pdf_eg", None)
            st.rerun()


def panel_plantillas() -> None:
    """Descarga de plantillas, siempre disponible."""
    with st.sidebar.expander("📥 Plantillas de ejemplo", expanded=False):
        for clave, etiqueta in carga.ETIQUETAS.items():
            st.download_button(
                f"Plantilla {etiqueta}",
                carga.plantilla(etiqueta),
                f"plantilla_{clave}.xlsx",
                key=f"pl_side_{clave}",
                use_container_width=True)


def panel_parametros() -> dict:
    """Umbrales editables en pantalla, con recálculo inmediato."""
    with st.sidebar.expander("⚙️ Parámetros de clasificación", expanded=False):
        st.caption(f"Escala común: 0 – {MAX_PJE} pts · {N_PREGUNTAS} preguntas")
        params = {
            "tau_pts": st.number_input(
                "τ · zona de ruido (pts)", 0.0, 30.0,
                float(UMBRALES["tau_pts"]), 0.5, key="p_tau",
                help="Por debajo de este cambio absoluto se considera que mantuvo su puntaje."),
            "salto_sub_pts": st.number_input(
                "Salto grande ↑ (pts)", 5.0, 250.0,
                float(UMBRALES["salto_sub_pts"]), 1.0, key="p_ssub"),
            "salto_baj_pts": st.number_input(
                "Salto grande ↓ (pts)", 5.0, 250.0,
                float(UMBRALES["salto_baj_pts"]), 1.0, key="p_sbaj"),
            "rel_sub_pct": st.number_input(
                "Cambio relativo ↑ (%)", 10.0, 500.0,
                float(UMBRALES["rel_sub_pct"]), 5.0, key="p_rsub"),
            "rel_baj_pct": st.number_input(
                "Cambio relativo ↓ (%)", 10.0, 100.0,
                float(UMBRALES["rel_baj_pct"]), 5.0, key="p_rbaj"),
            "percentil_salto": st.slider(
                "Percentil de atipicidad (R4)", 80, 99,
                int(UMBRALES["percentil_salto"]), key="p_pct"),
            "piso_atipico_pts": st.number_input(
                "Piso de atipicidad (pts)", 0.0, 100.0,
                float(UMBRALES["piso_atipico_pts"]), 1.0, key="p_piso"),
        }
        if st.button("Restaurar valores por defecto", use_container_width=True):
            for k in ("p_tau", "p_ssub", "p_sbaj", "p_rsub",
                      "p_rbaj", "p_pct", "p_piso"):
                st.session_state.pop(k, None)
            st.rerun()
        st.caption("R4 marca ~5% de la cohorte por construcción: es un detector "
                   "de atipicidad relativa, no evidencia de irregularidad.")
    return params


# ============================================================== VISTA 1
def vista_sumativo_i(params: dict) -> None:
    st.markdown("### Resultados Sumativo I")

    c1, c2 = st.columns([1.3, 1])
    with c1:
        df = widget_carga("Sumativo I", "s1")
    with c2:
        st.download_button("📥 Descargar plantilla Sumativo I",
                           carga.plantilla("Sumativo I"),
                           "plantilla_sumativo_I.xlsx", key="pl_s1",
                           use_container_width=True)

    if df is None:
        st.info("Cargue el archivo Excel del Sumativo I para iniciar el análisis. "
                "Debe contener: escuela, tipo, area, carnet, nombre, puntaje.")
        return

    rep = st.session_state["rep_s1"]
    k = st.columns(5)
    k[0].metric("Postulantes", rep["n"])
    k[1].metric("Puntaje máximo", f"{rep['max_obs']:.3f}")
    k[2].metric("Puntaje mínimo", f"{rep['min_obs']:.3f}")
    k[3].metric("Mediana", f"{rep['mediana']:.3f}")
    k[4].metric("Escuelas", rep["escuelas"])

    titulo_seccion("SUMATIVO I · Resultados")
    vista = filtros(df, None, "v1")
    tabla(vista, 460, key="t_s1")

    # ---------------- EMPATES: todas las carreras ----------------
    emp = bloque_empates(df, "I", "emp_s1")

    if len(rep["alertas"]):
        with st.expander(f"⚠️ Alertas de calidad de datos ({len(rep['alertas'])})"):
            tabla(rep["alertas"], 260, key="a_s1")

    hojas = {"Detalle": df, "Alertas": rep["alertas"],
             "Calidad": carga.resumen_calidad([rep])}
    hojas.update(hojas_empates(emp, "I"))
    boton_excel(hojas, params, "sumativo_I.xlsx", "x_s1")


# ============================================================== VISTAS 2 y 3
def vista_comparativa(params: dict, tres: bool = False) -> None:
    titulo = ("Resultados Sumativos I, II y III" if tres
              else "Resultados Sumativo I y II")
    st.markdown(f"### {titulo}")

    requeridos = ARCHIVOS if tres else ARCHIVOS[:2]
    columnas = st.columns(len(requeridos))
    for col, (clave, etiqueta) in zip(columnas, requeridos):
        with col:
            widget_carga(etiqueta, clave)

    faltan = [et for cl, et in requeridos if st.session_state.get(f"df_{cl}") is None]
    if faltan:
        st.warning("Para habilitar el análisis debe cargar obligatoriamente: " +
                   "**" + ", ".join(faltan) + "**.")
        cc = st.columns(len(requeridos))
        for col, (clave, etiqueta) in zip(cc, requeridos):
            with col:
                st.download_button(f"📥 Plantilla {etiqueta}",
                                   carga.plantilla(etiqueta),
                                   f"plantilla_{clave}.xlsx", key=f"pl_{clave}_c",
                                   use_container_width=True)
        return

    d1, r1 = obtener("Sumativo I")
    d2, r2 = obtener("Sumativo II")
    d3, r3 = obtener("Sumativo III") if tres else (None, None)

    # ---------------- emparejamiento y clasificación ----------------
    if tres:
        marco, nop12, nop23 = carga.consolidar_tres(d1, d2, d3)
        anal = est.analizar_transicion(marco, "S-2", "S-3", params)
        pares12, _ = carga.emparejar(d1, d2, "S-1", "S-2")
        anal_aux = est.analizar_transicion(pares12, "S-1", "S-2", params)
        eb, en = "S-2", "S-3"
        no_pares = pd.concat([nop12, nop23], ignore_index=True).drop_duplicates()
        alertas = carga.consolidar_alertas(r1, r2, r3)
        calidad = carga.resumen_calidad([r1, r2, r3])
        emp_src, emp_et, nombre_x = d3, "III", "sumativos_I_II_III.xlsx"
        cols_pje = ["Pje. S-1", "Pje. S-2", "Pje. S-3"]
    else:
        marco, no_pares = carga.emparejar(d1, d2, "S-1", "S-2")
        anal = est.analizar_transicion(marco, "S-1", "S-2", params)
        anal_aux = None
        eb, en = "S-1", "S-2"
        alertas = carga.consolidar_alertas(r1, r2)
        calidad = carga.resumen_calidad([r1, r2])
        emp_src, emp_et, nombre_x = d2, "II", "sumativos_I_II.xlsx"
        cols_pje = ["Pje. S-1", "Pje. S-2"]

    suf = f" ({eb} y {en})"
    col_cat = f"Análisis Puntajes{suf}"
    col_delta = f"Δ puntos{suf}"
    col_rel = f"Δ %{suf}"
    col_lb = f"% logro base{suf}"
    col_ln = f"% logro nuevo{suf}"
    col_regla = f"Regla{suf}"
    col_crit = f"Criterio{suf}"
    corte = anal.attrs["corte_atipico"]

    # ---------------- KPIs y distribución ----------------
    k = st.columns(5)
    for i, categoria in enumerate(est.CATEGORIAS):
        k[i].metric(categoria.replace(" en forma ", " "),
                    int((anal[col_cat].astype(str) == categoria).sum()))

    resumen = est.resumen_categorias(anal, col_cat)
    st.plotly_chart(viz.barras_categorias(resumen,
                    f"Distribución de categorías · {eb} → {en}"),
                    use_container_width=True)

    nota_tecnica(
        f"<b>Calibración en vivo:</b> {len(anal)} postulantes emparejados por carnet · "
        f"corte de atipicidad R4 = <b>{corte:.2f} pts</b>. "
        "Modifique los parámetros en la barra lateral para recalcular al instante.")

    # ---------------- tabla principal ----------------
    titulo_seccion(f"Análisis de puntajes ({eb} y {en})")
    vista = filtros(anal, col_cat, "vc3" if tres else "vc2")
    orden = (COLS_ID + cols_pje +
             [col_cat, col_delta, col_rel, col_lb, col_ln, col_regla, col_crit, "Alerta"])
    tabla(vista[[c for c in orden if c in vista.columns]], 480,
          key="t_c3" if tres else "t_c2")

    # ---------------- trayectoria individual ----------------
    with st.expander("👤 Trayectoria individual del postulante"):
        opciones = vista["nombre"].tolist()
        if opciones:
            sel = st.selectbox("Postulante", opciones,
                               key="sel_c3" if tres else "sel_c2")
            fila = anal.loc[anal["nombre"] == sel].iloc[0]
            ci, cd = st.columns([1.6, 1])
            with ci:
                st.plotly_chart(viz.trayectoria(fila, cols_pje, sel),
                                use_container_width=True)
            with cd:
                st.markdown(f"**Carnet:** {fila['carnet']}")
                st.markdown(f"**Escuela:** {fila['escuela']} · **Área:** {fila['area']}")
                st.markdown(f"**Categoría:** {fila[col_cat]}")
                st.markdown(f"**Regla aplicada:** {fila[col_regla]}")
                st.markdown(f"**Criterio:** {fila[col_crit]}")
                st.markdown(f"**Δ puntos:** {fila[col_delta]} · **Δ %:** {fila[col_rel]}")
                if str(fila.get("Alerta", "")).strip():
                    st.warning(fila["Alerta"])
        else:
            st.info("No hay postulantes con los filtros actuales.")

    # ---------------- EMPATES: todas las carreras ----------------
    emp = bloque_empates(emp_src, emp_et, "emp_c3" if tres else "emp_c2")

    # ---------------- disparados ----------------
    disp = est.disparados(anal, col_cat, col_delta, col_regla)
    titulo_seccion(f"Postulantes que subieron en forma desproporcionada ({eb} → {en})")
    if disp.empty:
        st.info("Ningún postulante en esta categoría con los parámetros actuales.")
    else:
        fig = viz.barras_disparados(
            disp, col_delta, col_cat,
            anal.attrs["parametros"]["salto_sub_pts"],
            f"Subidas desproporcionadas · {eb} → {en}")
        st.plotly_chart(fig, use_container_width=True)
        cols_disp = (COLS_ID + cols_pje + [col_delta, col_rel, col_cat,
                     col_regla, "Percentil del salto", "Auditoría"])
        tabla(disp[[c for c in cols_disp if c in disp.columns]], 330,
              key="d_c3" if tres else "d_c2")

    # ---------------- chi cuadrado ----------------
    chi = est.prueba_chi2(anal, col_cat, "escuela")
    if chi:
        with st.expander("🧪 Prueba de independencia χ² (categoría × escuela)"):
            st.write(f"**{chi['metodo']}** · χ² = {chi['chi2']} · "
                     f"gl = {chi['gl']} · p = {chi['p']:.5f}")
            if chi["significativo"]:
                st.warning("Existen diferencias significativas entre escuelas (p < 0.05).")
            else:
                st.success("No se detectan diferencias significativas entre escuelas.")
            if chi["celdas_esperadas_bajas"]:
                st.caption(f"{chi['celdas_esperadas_bajas']} celdas con frecuencia "
                           "esperada < 5: interprete el p-valor con cautela.")
            st.dataframe(chi["tabla"], use_container_width=True)

    # ---------------- alertas y no emparejados ----------------
    ca, cn = st.columns(2)
    with ca:
        with st.expander(f"⚠️ Alertas de calidad ({len(alertas)})"):
            tabla(alertas, 250, key="al_c")
    with cn:
        with st.expander(f"🔗 No emparejados ({len(no_pares)})"):
            tabla(no_pares, 250, key="np_c")

    # ---------------- exportación ----------------
    hojas = {
        "Detalle": anal,
        "Resumen": resumen,
        "Disparados": disp,
        "Alertas": alertas,
        "No emparejados": no_pares,
        "Calidad": calidad,
    }
    hojas.update(hojas_empates(emp, emp_et))
    if anal_aux is not None:
        hojas["Analisis S1-S2"] = anal_aux
        hojas["Resumen S1-S2"] = est.resumen_categorias(
            anal_aux, "Análisis Puntajes (S-1 y S-2)")
    boton_excel(hojas, anal.attrs["parametros"], nombre_x,
                "x_c3" if tres else "x_c2")

    st.session_state["ultimo_analisis"] = {
        "anal": anal, "col_cat": col_cat, "col_delta": col_delta,
        "col_regla": col_regla, "disp": disp, "resumen": resumen,
        "params": anal.attrs["parametros"],
    }


# ============================================================== VISTA 4
def vista_estadistica_general(params: dict) -> None:
    st.markdown("### Estadística General")
    st.caption("Los análisis se habilitan según los archivos cargados en las "
               "opciones anteriores del menú SUMATIVOS.")

    d1, r1 = obtener("Sumativo I")
    d2, r2 = obtener("Sumativo II")
    d3, r3 = obtener("Sumativo III")

    estado = st.columns(3)
    for col, (clave, etiqueta) in zip(estado, ARCHIVOS):
        df = st.session_state.get(f"df_{clave}")
        with col:
            if df is None:
                st.info(f"{etiqueta}: no cargado")
            else:
                st.success(f"{etiqueta}: {len(df)} registros")

    if all(x is None for x in (d1, d2, d3)):
        st.warning("Cargue al menos el Sumativo I en la opción correspondiente del menú, "
                   "o utilice «Datos de demostración» en la barra lateral.")
        return

    eg = est.estadistica_general(d1, d2, d3)
    graficos_png: list[bytes] = []
    tablas_pdf: dict[str, pd.DataFrame] = {}
    resumen_txt: dict[str, str] = {}
    hojas: dict[str, pd.DataFrame] = {
        "Alertas": carga.consolidar_alertas(r1, r2, r3),
        "Calidad": carga.resumen_calidad([r1, r2, r3]),
    }

    # ---------------------------------------------------- G1
    if d1 is not None:
        titulo_seccion("G1 · Sumativo I: puntajes máximos y mínimos por escuela")
        s = eg["S1"]
        k = st.columns(5)
        k[0].metric("Máximo", f"{s['maximo']:.3f}")
        k[1].metric("% de logro", f"{s['logro_max']:.2f} %")
        k[2].metric("Mínimo", f"{s['minimo']:.3f}")
        k[3].metric("Mediana", f"{s['mediana']:.3f}")
        k[4].metric("Empates en el máximo", s["n_empate_max"])
        st.success(f"🏆 **{s['top_nombre']}** · Carnet **{s['top_carnet']}** · "
                   f"Escuela **{s['top_escuela']}** · Puntaje **{s['maximo']:.3f}**")
        if s["n_empate_max"] > 1:
            st.warning(f"Hay {s['n_empate_max']} postulantes empatados en el puntaje máximo.")
            maximos = d1[pd.to_numeric(d1["puntaje"], errors="coerce").round(3)
                         == round(s["maximo"], 3)]
            tabla(maximos, 200, key="g1_emp")

        fig1 = viz.max_min_por_escuela(eg["max_min_escuela"])
        st.plotly_chart(fig1, use_container_width=True)
        tabla(eg["max_min_escuela"], 300, key="g1_tab")
        graficos_png.append(png(fig1))
        tablas_pdf["G1 · Máximos y mínimos por escuela (S-1)"] = eg["max_min_escuela"]
        hojas["Max_Min S1"] = eg["max_min_escuela"]
        resumen_txt["Sumativo I"] = (
            f"{s['n']} postulantes. Máximo {s['maximo']:.3f} "
            f"({s['logro_max']:.2f}% de logro), mínimo {s['minimo']:.3f}, "
            f"mediana {s['mediana']:.3f}, desviación estándar {s['desv']:.3f}.")

    # ---------------------------------------------------- G2 y G3
    transiciones = []
    if d1 is not None and d2 is not None:
        pares, nop = carga.emparejar(d1, d2, "S-1", "S-2")
        transiciones.append(("S-1", "S-2",
                             est.analizar_transicion(pares, "S-1", "S-2", params),
                             "G2 · Disparados S-1 → S-2", nop))
    if d2 is not None and d3 is not None:
        pares, nop = carga.emparejar(d2, d3, "S-2", "S-3")
        transiciones.append(("S-2", "S-3",
                             est.analizar_transicion(pares, "S-2", "S-3", params),
                             "G3 · Disparados S-2 → S-3", nop))

    if not transiciones and d1 is not None:
        st.info("Para los gráficos G2 y G3 debe cargar al menos dos sumativos.")

    no_pares_total = []
    for eb, en, anal, titulo, nop in transiciones:
        suf = f" ({eb} y {en})"
        cc, cd = f"Análisis Puntajes{suf}", f"Δ puntos{suf}"
        cr, crel = f"Regla{suf}", f"Δ %{suf}"
        no_pares_total.append(nop)

        titulo_seccion(titulo)
        disp = est.disparados(anal, cc, cd, cr)
        if disp.empty:
            st.info("Sin postulantes clasificados como «Subió en forma desproporcionada».")
        else:
            st.caption(f"{len(disp)} postulantes de {len(anal)} emparejados "
                       f"({len(disp)/len(anal)*100:.2f}%) · "
                       f"corte R4 = {anal.attrs['corte_atipico']:.2f} pts")
            fig = viz.barras_disparados(
                disp, cd, cc, anal.attrs["parametros"]["salto_sub_pts"], titulo)
            st.plotly_chart(fig, use_container_width=True)
            graficos_png.append(png(fig))
            cols_show = (COLS_ID + [f"Pje. {eb}", f"Pje. {en}", cd, crel,
                                    cc, cr, "Percentil del salto", "Auditoría"])
            visibles = disp[[c for c in cols_show if c in disp.columns]]
            tabla(visibles, 340, key=f"g_disp_{eb}_{en}")
            tablas_pdf[titulo] = visibles.head(35)
            resumen_txt[f"{eb} → {en}"] = (
                f"{len(anal)} emparejados; {len(disp)} subidas desproporcionadas "
                f"({len(disp)/len(anal)*100:.2f}%).")

        hojas[f"Detalle {eb}-{en}"] = anal
        hojas[f"Resumen {eb}-{en}"] = est.resumen_categorias(anal, cc)
        hojas[f"Disparados {eb}-{en}"] = disp

    if no_pares_total:
        hojas["No emparejados"] = pd.concat(no_pares_total,
                                            ignore_index=True).drop_duplicates()

    # ---------------------------------------------------- Panorama de empates
    titulo_seccion("Panorama de empates por sumativo (todas las carreras)")
    filas_emp = []
    for clave, etiqueta in ARCHIVOS:
        dfx = st.session_state.get(f"df_{clave}")
        if dfx is None:
            continue
        romana = {"s1": "I", "s2": "II", "s3": "III"}[clave]
        ex = est.empates(dfx)
        r = conteo_empates(ex)
        filas_emp.append({
            "Sumativo": etiqueta,
            "Registros empatados": r["total"],
            "Entre diferentes carreras": r["entre_carreras"],
            "Dentro de la misma carrera": r["misma_carrera"],
            "Puntajes con empate": r["grupos"],
        })
        hojas.update(hojas_empates(ex, romana))

    if filas_emp:
        tabla_emp = pd.DataFrame(filas_emp)
        tabla(tabla_emp, 200, key="eg_res_emp")
        hojas["Resumen empates"] = tabla_emp
        total_misma = int(tabla_emp["Dentro de la misma carrera"].sum())
        if total_misma:
            nota_tecnica(
                f"En el conjunto de los sumativos cargados hay <b>{total_misma} "
                "registros</b> empatados <b>dentro de la misma carrera</b>. "
                "Estos casos requieren atención prioritaria en la adjudicación "
                "de vacantes, porque los postulantes compiten por el mismo cupo.")
        resumen_txt["Empates"] = (
            f"Total de registros empatados: {int(tabla_emp['Registros empatados'].sum())}; "
            f"dentro de la misma carrera: {total_misma}.")
    else:
        st.info("No hay archivos cargados para el panorama de empates.")

    # ---------------------------------------------------- complementos de rigor
    disponibles = {et: st.session_state[f"df_{cl}"] for cl, et in ARCHIVOS
                   if st.session_state.get(f"df_{cl}") is not None}
    if len(disponibles) >= 2:
        titulo_seccion("Complementos de rigor estadístico")

        figb = viz.boxplot_sumativos(disponibles)
        st.plotly_chart(figb, use_container_width=True)
        graficos_png.append(png(figb))
        nota_tecnica("Si las distribuciones difieren marcadamente, los exámenes "
                     "pudieron tener dificultad desigual: las variaciones masivas "
                     "serían entonces un artefacto de la prueba, no del postulante.")

        if eg.get("friedman"):
            f = eg["friedman"]
            st.write(f"**Prueba de Friedman** (medidas repetidas, n = {f['n']}): "
                     f"estadístico = {f['stat']}, p = {f['p']:.5f}")
            if f["significativo"]:
                st.warning("Se rechaza la igualdad entre sumativos: existe un cambio "
                           "sistemático de rendimiento en la cohorte.")
            else:
                st.success("No se detecta cambio sistemático significativo entre sumativos.")
            resumen_txt["Friedman"] = (f"n={f['n']}, estadístico={f['stat']}, "
                                       f"p={f['p']:.5f}, "
                                       f"significativo={'sí' if f['significativo'] else 'no'}")

        for clave, etiqueta in (("spearman_12", "S-1 vs S-2"),
                                ("spearman_23", "S-2 vs S-3")):
            if eg.get(clave):
                r = eg[clave]
                st.write(f"**Correlación de Spearman {etiqueta}:** ρ = {r['rho']} "
                         f"(p = {r['p']:.5g}, n = {r['n']})")
                st.caption("Valores altos de ρ indican estabilidad del ranking; "
                           "los casos «disparados» resultan entonces más anómalos.")
                resumen_txt[f"Spearman {etiqueta}"] = (f"rho={r['rho']}, "
                                                       f"p={r['p']:.5g}, n={r['n']}")

        if len(transiciones) == 2:
            a1 = transiciones[0][2][["carnet", "Análisis Puntajes (S-1 y S-2)"]]
            a2 = transiciones[1][2][["carnet", "Análisis Puntajes (S-2 y S-3)"]]
            mm = a1.merge(a2, on="carnet")
            if len(mm):
                matriz = pd.crosstab(mm["Análisis Puntajes (S-1 y S-2)"],
                                     mm["Análisis Puntajes (S-2 y S-3)"])
                figm = viz.heatmap_transiciones(matriz)
                st.plotly_chart(figm, use_container_width=True)
                graficos_png.append(png(figm))
                hojas["Transiciones"] = matriz.reset_index()

    # ---------------------------------------------------- exportación
    st.markdown("---")
    titulo_seccion("Reportes institucionales")
    c1, c2 = st.columns(2)
    with c1:
        boton_excel(hojas, params, "estadistica_general.xlsx", "x_eg")
    with c2:
        generar = st.button("📄 Generar informe PDF", use_container_width=True)

    if generar:
        with st.spinner("Generando informe institucional..."):
            try:
                datos = reportes.exportar_pdf(
                    resumen_txt, tablas_pdf, graficos_png,
                    st.session_state[auth.SESSION_KEY]["nombre"], params, eg)
                st.session_state["pdf_eg"] = datos
            except Exception as exc:                             # noqa: BLE001
                st.error(f"No se pudo generar el PDF: {exc}")

    if st.session_state.get("pdf_eg"):
        st.download_button("⬇️ Descargar informe PDF",
                           st.session_state["pdf_eg"],
                           f"informe_sumativos_{datetime.now():%Y%m%d_%H%M}.pdf",
                           "application/pdf", use_container_width=True,
                           key="dl_pdf_eg")
    if not graficos_png:
        st.caption("Nota: para incrustar los gráficos en el PDF instale "
                   "`pip install kaleido`. Sin esa librería el PDF incluye "
                   "todas las tablas y el análisis textual.")


# ============================================================== encabezado
def encabezado() -> None:
    """
    Encabezado institucional.
    El logo se dibuja en un contenedor de ancho fijo para que no se recorte.
    """
    logo = ruta_logo()
    try:
        c_img, c_txt = st.columns([1, 9], vertical_alignment="center")
    except TypeError:
        c_img, c_txt = st.columns([1, 9])

    with c_img:
        if logo.exists():
            st.markdown('<div class="header-logo-wrap">', unsafe_allow_html=True)
            st.image(str(logo), use_container_width=True)
            st.markdown("</div>", unsafe_allow_html=True)

    with c_txt:
        st.markdown(
            f'<div class="app-header-txt"><h1>{INST["dependencia"]}</h1>'
            f'<p>{INST["titulo"]}</p></div>', unsafe_allow_html=True)

    st.markdown('<hr style="border:2px solid #1a237e;margin:.4rem 0 1.2rem 0">',
                unsafe_allow_html=True)


# ============================================================== main
def main() -> None:
    sesion = auth.exigir_sesion()

    with st.sidebar:
        logo = ruta_logo()
        if logo.exists():
            st.image(str(logo), width=95)
        st.markdown('<div class="sidebar-titulo">SUMATIVOS</div>',
                    unsafe_allow_html=True)
        opcion = st.radio("Menú", OPCIONES, label_visibility="collapsed",
                          key="opcion_menu")
        st.markdown("---")
        params = panel_parametros()
        panel_plantillas()
        panel_demo()
        st.markdown("---")
        st.caption(f"👤 {sesion['nombre']}")
        st.caption(f"Escala: 0 – {MAX_PJE} pts")
        if st.button("Cerrar sesión", use_container_width=True):
            auth.cerrar_sesion()
            st.rerun()

    encabezado()

    if opcion == OPCIONES[0]:
        vista_sumativo_i(params)
    elif opcion == OPCIONES[1]:
        vista_comparativa(params, tres=False)
    elif opcion == OPCIONES[2]:
        vista_comparativa(params, tres=True)
    else:
        vista_estadistica_general(params)


if __name__ == "__main__":
    main()
