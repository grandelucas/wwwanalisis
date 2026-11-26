"""Gráficos Plotly con la paleta institucional."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from modules.configuracion import MAX_PJE
from modules.estadistica import CATEGORIAS, COLORES

AZUL = "#1a237e"
PLANTILLA = "plotly_white"


def _base(fig, altura=430, titulo=None):
    fig.update_layout(template=PLANTILLA, height=altura, title=titulo,
                      title_font=dict(color=AZUL, size=16),
                      margin=dict(l=40, r=30, t=60, b=40),
                      font=dict(size=12))
    return fig


def barras_categorias(tabla: pd.DataFrame, titulo="Distribución por categoría"):
    fig = px.bar(tabla, x="Categoría", y="Frecuencia", color="Categoría",
                 text="Porcentaje", color_discrete_map=COLORES)
    fig.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
    fig.update_layout(showlegend=False, xaxis_tickangle=-12, xaxis_title="",
                      yaxis_title="Postulantes")
    return _base(fig, 440, titulo)


def max_min_por_escuela(tabla: pd.DataFrame):
    """G1: máximos y mínimos del Sumativo I por escuela."""
    d = tabla.copy()
    d["escuela"] = d["escuela"].astype(str)
    fig = go.Figure()
    fig.add_bar(x=d["escuela"], y=d["maximo"], name="Máximo",
                marker_color=AZUL, text=d["maximo"].round(2), textposition="outside")
    fig.add_bar(x=d["escuela"], y=d["minimo"], name="Mínimo",
                marker_color="#9fa8da", text=d["minimo"].round(2), textposition="outside")
    fig.add_hline(y=MAX_PJE, line_dash="dot", line_color="#b71c1c",
                  annotation_text=f"Máximo teórico {MAX_PJE}")
    fig.update_layout(barmode="group", xaxis_title="Escuela", yaxis_title="Puntaje",
                      legend=dict(orientation="h", y=1.12))
    return _base(fig, 470, "Sumativo I · Puntajes máximos y mínimos por escuela")


def barras_disparados(d: pd.DataFrame, col_delta: str, col_cat: str,
                      corte: float, titulo: str, top: int = 30):
    """G2 / G3: solo subidas desproporcionadas, ordenadas por magnitud."""
    if d.empty:
        fig = go.Figure()
        fig.add_annotation(text="Sin postulantes en esta categoría",
                           showarrow=False, font=dict(size=15, color="#777"))
        return _base(fig, 300, titulo)
    dd = d.head(top).copy()
    dd["etiqueta"] = dd["nombre"].str.slice(0, 34) + " · C" + dd["carnet"].astype(str)
    dd = dd.sort_values(col_delta)
    fig = px.bar(dd, x=col_delta, y="etiqueta", orientation="h",
                 color_discrete_sequence=[AZUL], text=col_delta,
                 hover_data=["escuela", "carnet", "nombre"])
    fig.update_traces(texttemplate="%{text:.1f}", textposition="outside")
    fig.add_vline(x=corte, line_dash="dash", line_color="#b71c1c",
                  annotation_text=f"Umbral {corte:g} pts")
    fig.update_layout(xaxis_title="Δ puntos", yaxis_title="",
                      height=max(360, 26 * len(dd) + 130))
    return _base(fig, max(360, 26 * len(dd) + 130), titulo)


def boxplot_sumativos(dfs: dict[str, pd.DataFrame]):
    partes = []
    for et, d in dfs.items():
        t = d[["puntaje"]].copy()
        t["Sumativo"] = et
        partes.append(t)
    largo = pd.concat(partes, ignore_index=True)
    fig = px.box(largo, x="Sumativo", y="puntaje", points="outliers",
                 color="Sumativo", color_discrete_sequence=[AZUL, "#42a5f5", "#9fa8da"])
    fig.update_layout(showlegend=False, yaxis_title="Puntaje")
    return _base(fig, 430, "Comparación de distribuciones entre sumativos")


def trayectoria(fila: pd.Series, cols: list[str], titulo: str):
    vals = [fila[c] for c in cols]
    fig = go.Figure(go.Scatter(x=cols, y=vals, mode="lines+markers+text",
                               line=dict(color=AZUL, width=3),
                               marker=dict(size=10),
                               text=[f"{v:.2f}" if pd.notna(v) else "—" for v in vals],
                               textposition="top center"))
    fig.update_layout(yaxis_title="Puntaje", xaxis_title="")
    return _base(fig, 340, titulo)


def heatmap_transiciones(matriz: pd.DataFrame):
    fig = px.imshow(matriz, text_auto=True, aspect="auto",
                    color_continuous_scale="Blues",
                    labels=dict(x="Categoría S-2 → S-3", y="Categoría S-1 → S-2",
                                color="Postulantes"))
    return _base(fig, 470, "Matriz de transiciones entre categorías")