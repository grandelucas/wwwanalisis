# Análisis de Sumativos CEPUNT — UNT
Área de Procesamiento de Datos · Sistema web Streamlit

## Instalación
```bat
cd /d C:\ANALISIS_CEPUNT
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
pip install kaleido          REM opcional: gráficos dentro del PDF
```

## Crear credenciales (una sola vez)
```bat
python scripts\crear_usuario.py --usuario admin --nombre "NOMBRE DEL RESPONSABLE"
```
La clave se solicita de forma oculta y se guarda **hasheada con bcrypt** en `.env`.
Las credenciales **no están en el código fuente**.

## Ejecutar
```bat
streamlit run app.py
```

## Tests de aceptación
```bat
pytest -q
```

## Modelo estadístico (regla jerárquica R0–R5)
| Regla | Condición | Resultado |
|---|---|---|
| R0 | floor(P_base) = floor(P_nuevo) | Mantuvo su puntaje |
| R1 | \|Δ\| < τ (4 pts) | Mantuvo su puntaje |
| R2 | Δ ≥ 45 pts o Δ ≤ −30 pts | Desproporcionada |
| R3 | Δ% ≥ 60% o \|Δ%\| ≥ 50% | Desproporcionada |
| R4 | \|Δ\| ≥ máx(20, P95 de \|Δ\|) | Desproporcionada |
| R5 | resto | Proporcional |

Escala común: 0 – 407.9 puntos, 100 preguntas en los tres sumativos.
Se analiza **únicamente el puntaje final**; no se reconstruyen aciertos ni penalizaciones.
Todos los umbrales son editables en `config.json` y en la barra lateral (calibración en vivo).
Cada fila informa la regla que determinó su categoría (columna `Criterio`).

**R4 es un detector de atipicidad relativa**: marca ~5% de la cohorte por construcción;
no constituye por sí solo evidencia de irregularidad.