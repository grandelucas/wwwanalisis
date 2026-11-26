"""Exportación profesional a Excel multihoja y PDF institucional."""
from __future__ import annotations

import io
from datetime import datetime

import pandas as pd
from fpdf import FPDF

from modules.configuracion import INST, MAX_PJE, ruta_logo

AZUL = (26, 35, 126)


# ------------------------------------------------------------------ Excel
def exportar_excel(hojas: dict[str, pd.DataFrame], responsable: str,
                   parametros: dict) -> bytes:
    meta = pd.DataFrame(
        [{"Parámetro": k, "Valor": v} for k, v in parametros.items()] +
        [{"Parámetro": "puntaje_maximo", "Valor": MAX_PJE},
         {"Parámetro": "responsable", "Valor": responsable},
         {"Parámetro": "fecha_generacion",
          "Valor": datetime.now().strftime("%d/%m/%Y %H:%M:%S")},
         {"Parámetro": "dependencia", "Valor": INST["dependencia"]}]
    )
    hojas = {**hojas, "Parametros": meta}

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="xlsxwriter") as w:
        wb = w.book
        f_hdr = wb.add_format({"bold": True, "bg_color": "#1a237e",
                               "font_color": "white", "border": 1, "valign": "vcenter"})
        f_num = wb.add_format({"num_format": "0.000"})
        for nombre, datos in hojas.items():
            hoja = nombre[:31]
            df = datos.copy() if isinstance(datos, pd.DataFrame) else pd.DataFrame()
            if df.empty:
                df = pd.DataFrame({"Observación": ["Sin registros en esta sección"]})
            df = df.astype(object).where(pd.notna(df), "")
            df.to_excel(w, index=False, sheet_name=hoja)
            ws = w.sheets[hoja]
            for j, col in enumerate(df.columns):
                ws.write(0, j, str(col), f_hdr)
                ancho = min(46, max(14, int(df[col].astype(str).str.len().max() or 12) + 3,
                                    len(str(col)) + 3))
                ws.set_column(j, j, ancho, f_num if "Pje" in str(col) or "Δ" in str(col) else None)
            ws.freeze_panes(1, 0)
            ws.autofilter(0, 0, len(df), len(df.columns) - 1)
    return buf.getvalue()


# -------------------------------------------------------------------- PDF
def _txt(s) -> str:
    """fpdf con fuentes core usa latin-1; se sanea sin perder información."""
    return str(s).encode("latin-1", "replace").decode("latin-1")


class InformePDF(FPDF):
    def header(self):
        logo = ruta_logo()
        if logo.exists():
            self.image(str(logo), x=12, y=8, w=18)
        self.set_xy(34, 9)
        self.set_font("Helvetica", "B", 12)
        self.set_text_color(*AZUL)
        self.cell(0, 5, _txt(INST["universidad"]), ln=1)
        self.set_x(34)
        self.set_font("Helvetica", "", 9)
        self.set_text_color(60, 60, 60)
        self.cell(0, 5, _txt(INST["dependencia"]), ln=1)
        self.ln(6)
        self.set_draw_color(*AZUL)
        self.line(12, self.get_y(), 198, self.get_y())
        self.ln(4)

    def footer(self):
        self.set_y(-14)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(120, 120, 120)
        self.cell(0, 8, _txt(f"Análisis de Sumativos CEPUNT · Página {self.page_no()}"),
                  align="C")

    def titulo(self, texto):
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(*AZUL)
        self.multi_cell(0, 7, _txt(texto))
        self.ln(2)

    def parrafo(self, texto, tam=9):
        self.set_font("Helvetica", "", tam)
        self.set_text_color(30, 30, 30)
        self.multi_cell(0, 5, _txt(texto))
        self.ln(1)

    def tabla(self, df: pd.DataFrame, anchos: list[int], max_filas=35):
        self.set_font("Helvetica", "B", 8)
        self.set_fill_color(*AZUL)
        self.set_text_color(255, 255, 255)
        for col, a in zip(df.columns, anchos):
            self.cell(a, 7, _txt(str(col)[:26]), border=1, fill=True, align="C")
        self.ln()
        self.set_font("Helvetica", "", 8)
        self.set_text_color(30, 30, 30)
        for i, (_, fila) in enumerate(df.head(max_filas).iterrows()):
            if self.get_y() > 265:
                self.add_page()
            fill = i % 2 == 0
            self.set_fill_color(245, 247, 251)
            for v, a in zip(fila.values, anchos):
                self.cell(a, 6, _txt(str(v)[:34]), border=1, fill=fill)
            self.ln()
        if len(df) > max_filas:
            self.parrafo(f"(Se muestran {max_filas} de {len(df)} registros; "
                         "el detalle completo está en el Excel adjunto.)", 8)


def exportar_pdf(resumen: dict, tablas: dict[str, pd.DataFrame],
                 graficos: list[bytes], responsable: str,
                 parametros: dict, eg: dict) -> bytes:
    pdf = InformePDF()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    pdf.titulo("INFORME DE ANÁLISIS DE PUNTAJES SUMATIVOS")
    pdf.parrafo(f"Responsable: {responsable}")
    pdf.parrafo("Fecha y hora de generación: " +
                datetime.now().strftime("%d/%m/%Y %H:%M:%S"))
    pdf.parrafo(f"Escala del examen: 0 a {MAX_PJE} puntos · "
                f"{INST.get('titulo','')}")

    pdf.titulo("1. Parámetros aplicados")
    pdf.tabla(pd.DataFrame([{"Parámetro": k, "Valor": v}
                            for k, v in parametros.items()]), [90, 90])

    pdf.titulo("2. Resumen ejecutivo")
    for et, info in resumen.items():
        pdf.parrafo(f"{et}: {info}")

    if eg.get("S1"):
        s = eg["S1"]
        pdf.titulo("3. Sumativo I · Máximo y mínimo")
        pdf.parrafo(
            f"Puntaje máximo: {s['maximo']:.3f} ({s['logro_max']:.2f}% de logro). "
            f"Postulante: {s['top_nombre']} · Carnet {s['top_carnet']} · "
            f"Escuela {s['top_escuela']}. "
            f"Registros empatados en el máximo: {s['n_empate_max']}. "
            f"Puntaje mínimo: {s['minimo']:.3f}. "
            f"Media {s['media']:.3f} · Mediana {s['mediana']:.3f} · "
            f"Desviación estándar {s['desv']:.3f} · n = {s['n']}.")

    if eg.get("friedman"):
        f = eg["friedman"]
        pdf.titulo("4. Prueba de Friedman (medidas repetidas)")
        pdf.parrafo(
            f"n = {f['n']} postulantes presentes en los tres sumativos. "
            f"Estadístico = {f['stat']}, p = {f['p']:.5f}. " +
            ("Se rechaza la hipótesis de igualdad: existe un cambio sistemático "
             "de rendimiento entre sumativos. Las variaciones masivas pueden "
             "reflejar dificultad desigual de los exámenes y no desempeño individual."
             if f["significativo"] else
             "No se detecta cambio sistemático significativo entre sumativos."))

    for clave, etiqueta in (("spearman_12", "S-1 vs S-2"), ("spearman_23", "S-2 vs S-3")):
        if eg.get(clave):
            r = eg[clave]
            pdf.parrafo(f"Correlación de Spearman {etiqueta}: rho = {r['rho']} "
                        f"(p = {r['p']:.5g}, n = {r['n']}). "
                        "Valores altos indican estabilidad del ranking; los casos "
                        "'disparados' resultan entonces más anómalos.")

    for nombre, df in tablas.items():
        if df is None or df.empty:
            continue
        pdf.add_page()
        pdf.titulo(nombre)
        anchos = [186 // len(df.columns)] * len(df.columns)
        pdf.tabla(df, anchos)

    for i, png in enumerate(graficos, start=1):
        if not png:
            continue
        pdf.add_page()
        pdf.titulo(f"Gráfico {i}")
        pdf.image(io.BytesIO(png), x=12, w=186)

    pdf.add_page()
    pdf.titulo("Nota metodológica")
    pdf.parrafo(
        "La clasificación aplica una regla jerárquica R0-R5 sobre el puntaje final. "
        "R0 reproduce el criterio institucional CEPUNT (partes enteras iguales). "
        "R1 define la zona de ruido de medición. R2 evalúa la magnitud absoluta del "
        "salto con umbrales asimétricos para subida y bajada. R3 evalúa el cambio "
        "relativo al puntaje base, capturando bases bajas. R4 es un detector de "
        "atipicidad RELATIVA respecto a la cohorte del ciclo: por construcción marca "
        "aproximadamente el 5% de los registros, por lo que no constituye por sí solo "
        "evidencia de irregularidad. R5 clasifica los cambios mesurados. Cada registro "
        "informa la regla que determinó su categoría (columna Criterio), garantizando "
        "trazabilidad completa. Los empates se evalúan con parte entera y decimal "
        "(3 decimales) entre postulantes de diferentes escuelas.")
    pdf.parrafo(f"Documento generado por: {responsable}")

    return bytes(pdf.output())