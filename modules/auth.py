"""
================================================================================
 MÓDULO DE AUTENTICACIÓN
 Sistema "Análisis de Sumativos" · CEPUNT - UNT
 Área de Procesamiento de Datos
--------------------------------------------------------------------------------
 CORRECCIÓN v2.2
   * El logo GRIFO.png se muestra CENTRADO en la pantalla de login mediante
     un contenedor flex (el text-align no centraba la imagen de Streamlit).
   * La tarjeta de login ahora es un contenedor real de Streamlit, de modo que
     el fondo, el borde superior azul y la sombra envuelven todo el formulario.
   * Búsqueda robusta del logo institucional (raíz, assets, modules, recursiva).
   * Credenciales fuera del código fuente: archivo .env con hash bcrypt.
================================================================================
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import bcrypt
import streamlit as st
from dotenv import load_dotenv

from modules.configuracion import RAIZ


# ==============================================================================
# CONFIGURACIÓN GENERAL
# ==============================================================================

SESSION_KEY = "auth_sesion"

# Se carga explícitamente el .env ubicado en la raíz del proyecto
load_dotenv(RAIZ / ".env")

AZUL_INSTITUCIONAL = "#1a237e"


class ErrorCredenciales(RuntimeError):
    """Error cuando no existen credenciales configuradas en el archivo .env."""
    pass


# ==============================================================================
# LOGO INSTITUCIONAL
# ==============================================================================

def buscar_logo() -> Path | None:
    """
    Busca el logo institucional GRIFO.png de forma robusta.

    Orden de búsqueda:
      1. C:\\ANALISIS_CEPUNT\\GRIFO.png
      2. C:\\ANALISIS_CEPUNT\\assets\\GRIFO.png
      3. C:\\ANALISIS_CEPUNT\\modules\\GRIFO.png
      4. Búsqueda recursiva dentro del proyecto (cualquier capitalización).

    Evita que el logo no aparezca por diferencias de ruta al ejecutar Streamlit
    desde otra carpeta o por cambios en el working directory.
    """
    candidatos = [
        RAIZ / "GRIFO.png",
        RAIZ / "grifo.png",
        RAIZ / "assets" / "GRIFO.png",
        RAIZ / "assets" / "grifo.png",
        RAIZ / "modules" / "GRIFO.png",
        RAIZ / "modules" / "grifo.png",
    ]

    for ruta in candidatos:
        if ruta.exists() and ruta.is_file():
            return ruta

    for archivo in RAIZ.rglob("*"):
        if archivo.is_file() and archivo.name.lower() == "grifo.png":
            return archivo

    return None


def mostrar_logo_login(ancho: int = 130) -> None:
    """
    Muestra el logo INSTITUCIONAL CENTRADO.

    Corrección aplicada:
      La imagen se envuelve en un div con display:flex y justify-content:center.
      Streamlit alinea st.image al inicio de su contenedor; text-align no lo
      centra porque el contenedor interno es flex. Con este envoltorio el
      centrado funciona de forma estable en cualquier versión de Streamlit.
    """
    logo = buscar_logo()

    if logo is None:
        st.warning(
            "No se encontró el logo GRIFO.png. "
            f"Verifique que el archivo exista en: {RAIZ / 'GRIFO.png'}"
        )
        return

    izquierda, centro, derecha = st.columns([1, 2, 1])
    with centro:
        st.markdown('<div class="logo-login-centrado">', unsafe_allow_html=True)
        st.image(str(logo), width=ancho)
        st.markdown("</div>", unsafe_allow_html=True)


# ==============================================================================
# ESTILOS DE LA PANTALLA DE LOGIN
# ==============================================================================

def _estilos_login() -> None:
    """CSS específico del login: centrado del logo, tarjeta y rótulos."""
    st.markdown(
        f"""
        <style>
            /* ---------- Centrado real del logo ---------- */
            .logo-login-centrado {{
                display: flex;
                justify-content: center;
                align-items: center;
                width: 100%;
                margin: 0 auto 0.6rem auto;
            }}
            .logo-login-centrado img,
            .logo-login-centrado [data-testid="stImage"] {{
                margin-left: auto !important;
                margin-right: auto !important;
                display: block !important;
            }}
            div[data-testid="stImage"] {{
                display: flex;
                justify-content: center;
            }}

            /* ---------- Tarjeta de acceso ---------- */
            div[data-testid="stVerticalBlockBorderWrapper"] {{
                background: #ffffff;
                border: 1px solid #e3e6ef !important;
                border-top: 5px solid {AZUL_INSTITUCIONAL} !important;
                border-radius: 12px !important;
                box-shadow: 0 6px 22px rgba(26, 35, 126, .10);
                padding: 1.4rem 1.6rem 1.2rem 1.6rem !important;
            }}

            /* ---------- Rótulos institucionales ---------- */
            .login-inst {{
                color: {AZUL_INSTITUCIONAL};
                font-weight: 700;
                font-size: 1.05rem;
                line-height: 1.45;
                margin: 0.4rem 0 0.2rem 0;
                text-align: center;
            }}
            .login-sub {{
                color: {AZUL_INSTITUCIONAL};
                font-weight: 600;
                font-size: 0.98rem;
                letter-spacing: 0.4px;
                margin-bottom: 1.0rem;
                text-align: center;
            }}
            .login-pie {{
                color: #6b7280;
                font-size: 0.78rem;
                text-align: center;
                margin-top: 0.9rem;
            }}

            /* ---------- Botón de ingreso ---------- */
            div[data-testid="stFormSubmitButton"] button {{
                background-color: {AZUL_INSTITUCIONAL};
                color: #ffffff;
                font-weight: 600;
                border: none;
                border-radius: 8px;
                height: 2.7rem;
            }}
            div[data-testid="stFormSubmitButton"] button:hover {{
                background-color: #303f9f;
                color: #ffffff;
            }}

            /* ---------- Espaciado superior ---------- */
            .login-espacio {{ height: 2.2rem; }}
        </style>
        """,
        unsafe_allow_html=True,
    )


# ==============================================================================
# CREDENCIALES
# ==============================================================================

def _leer_credenciales() -> tuple[str, str, str, int]:
    """
    Lee las credenciales desde el archivo .env.

    Variables esperadas:
        APP_USER=admin
        APP_PASSWORD_HASH=hash_bcrypt
        APP_NOMBRE_RESPONSABLE="Nombre del responsable"
        APP_SESSION_MINUTOS=120
    """
    usuario = os.getenv("APP_USER", "").strip()
    hash_ = os.getenv("APP_PASSWORD_HASH", "").strip()
    nombre = os.getenv("APP_NOMBRE_RESPONSABLE", "").strip()

    try:
        minutos = int(os.getenv("APP_SESSION_MINUTOS", "120"))
    except ValueError:
        minutos = 120

    if not usuario or not hash_:
        raise ErrorCredenciales(
            "No se encontraron credenciales configuradas.\n\n"
            "Ejecute primero:\n\n"
            "    python scripts\\crear_usuario.py"
        )

    return usuario, hash_, nombre or usuario, minutos


def verificar(usuario: str, clave: str) -> bool:
    """Verifica usuario y clave usando bcrypt. La clave nunca está en el código."""
    try:
        usuario_esperado, hash_, _, _ = _leer_credenciales()
    except ErrorCredenciales:
        raise

    if usuario.strip().lower() != usuario_esperado.strip().lower():
        return False

    try:
        return bcrypt.checkpw(clave.encode("utf-8"), hash_.encode("utf-8"))
    except ValueError:
        return False


def nombre_responsable() -> str:
    """Devuelve el nombre completo del responsable autenticado."""
    try:
        return _leer_credenciales()[2]
    except ErrorCredenciales:
        return "Responsable no identificado"


# ==============================================================================
# SESIÓN
# ==============================================================================

def _sesion_valida() -> bool:
    """Verifica si existe una sesión activa y vigente."""
    sesion = st.session_state.get(SESSION_KEY)

    if not sesion:
        return False

    if time.time() > sesion.get("expira", 0):
        st.session_state.pop(SESSION_KEY, None)
        return False

    return True


def cerrar_sesion() -> None:
    """Cierra la sesión y limpia los archivos cargados de memoria."""
    for clave in (SESSION_KEY, "opcion_menu", "ultimo_analisis", "pdf_eg"):
        st.session_state.pop(clave, None)

    for clave in list(st.session_state.keys()):
        if clave.startswith(("df_", "rep_", "up_")):
            st.session_state.pop(clave, None)


# ==============================================================================
# PANTALLA DE LOGIN
# ==============================================================================

def pantalla_login() -> None:
    """
    Pantalla inicial de logeo.

    Estructura:
        [ espacio ]
        [ columna central ]
            └── tarjeta (contenedor con borde)
                  ├── LOGO GRIFO.png  ← CENTRADO
                  ├── Universidad Nacional de Trujillo
                  ├── CEPUNT - Área de Procesamiento de Datos
                  ├── Inicio de Sesión
                  └── formulario (usuario, clave, botón Ingresar)
    """
    _estilos_login()
    st.markdown('<div class="login-espacio"></div>', unsafe_allow_html=True)

    _, centro, _ = st.columns([1, 1.25, 1])

    with centro:
        # Contenedor real: el fondo y el borde envuelven todo el contenido
        try:
            tarjeta = st.container(border=True)
        except TypeError:
            # Compatibilidad con versiones antiguas de Streamlit
            tarjeta = st.container()

        with tarjeta:
            # ---------- LOGO CENTRADO ----------
            mostrar_logo_login(ancho=130)

            st.markdown(
                """
                <div class="login-inst">
                    Universidad Nacional de Trujillo<br>
                    CEPUNT - Área de Procesamiento de Datos
                </div>
                <div class="login-sub">Inicio de Sesión</div>
                """,
                unsafe_allow_html=True,
            )

            try:
                _leer_credenciales()
            except ErrorCredenciales as exc:
                st.error(str(exc))
                st.stop()

            with st.form("form_login", clear_on_submit=False):
                usuario = st.text_input(
                    "Usuario",
                    placeholder="admin",
                    key="login_usuario",
                )
                clave = st.text_input(
                    "Clave",
                    type="password",
                    key="login_clave",
                )
                ingresar = st.form_submit_button(
                    "Ingresar",
                    use_container_width=True,
                )

            if ingresar:
                if verificar(usuario, clave):
                    _, _, nombre, minutos = _leer_credenciales()
                    st.session_state[SESSION_KEY] = {
                        "usuario": usuario.strip(),
                        "nombre": nombre,
                        "expira": time.time() + minutos * 60,
                    }
                    st.success("Acceso correcto. Ingresando al sistema...")
                    st.rerun()
                else:
                    st.error("Usuario o clave incorrectos.")

            st.markdown(
                '<div class="login-pie">'
                'Sistema de Análisis de Sumativos · Acceso restringido'
                '</div>',
                unsafe_allow_html=True,
            )


def exigir_sesion() -> dict:
    """Exige sesión activa. Si no la hay, muestra el login y detiene la ejecución."""
    if not _sesion_valida():
        pantalla_login()
        st.stop()

    return st.session_state[SESSION_KEY]