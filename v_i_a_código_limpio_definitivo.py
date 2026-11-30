# -*- coding: utf-8 -*-
"""
V.Í.A — Dashboard Línea 2 Metro CDMX (versión Streamlit)

Migración 1:1 del dashboard de Google Colab (ipywidgets) a Streamlit nativo.
  1) Base de estaciones, escenarios, conexiones y motor de cálculo (_calc_via) — SIN CAMBIOS
  2) Logo "Logo Via.jpeg" (raíz del repo) con _quitar_fondo_blanco_via; si no existe, uploader opcional
  3) Dashboard con pestañas (Andén/Usuario, Convoys, Interior Vagón, Backend)

Ejecutar local:   streamlit run app.py
Dependencias:     streamlit, numpy, pandas, matplotlib, pillow  (ver requirements.txt)
"""
import streamlit as st

st.set_page_config(page_title="V.Í.A — Línea 2 Metro CDMX", layout="wide")

import base64, io, os, glob, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import streamlit.components.v1 as components
from PIL import Image

# ===================== BASE Y MOTOR DE CÁLCULO (idéntico al original) =====================
# --- 1. PARÁMETROS BASE (PUEDES AJUSTARLOS CUANDO QUIERAS) ---
FREQ_BASE_REF = 17.14      # Frecuencia de referencia (trenes por hora)
T_PARADA_MIN = 25.0 / 60.0 # Tiempo de parada en estación (25 seg en minutos)
CAPACIDAD_TREN = 1530      # Capacidad de referencia por tren (9 carros)
PESO_PAX_T = 0.075         # Peso promedio por pasajero (toneladas)

_datos_l2 = [
    (1,  "Tasqueña",            0.0000, 50891.1),
    (2,  "General Anaya",       1.2003, 17828.2),
    (3,  "Ermita",              0.9969, 12999.8),
    (4,  "Portales",            0.8945, 16303.7),
    (5,  "Nativitas",           1.0782, 16000.1),
    (6,  "Villa de Cortés",     0.9042, 14212.6),
    (7,  "Xola",                0.8568, 17092.7),
    (8,  "Viaducto",            0.6363, 13671.9),
    (9,  "Chabacano",           0.9339, 20661.9),
    (10, "San Antonio Abad",    0.7691, 15277.5),
    (11, "Pino Suárez",         0.9449, 30952.2),
    (12, "Zócalo/Tenochtitlan", 0.9055, 37728.4),
    (13, "Allende",             0.5915, 24821.5),
    (14, "Bellas Artes",        0.5059, 22486.2),
    (15, "Hidalgo",             0.6024, 26426.8),
    (16, "Revolución",          0.7579, 24882.2),
    (17, "San Cosme",           0.7374, 17821.4),
    (18, "Normal",              0.7535, 27938.2),
    (19, "Colegio Militar",     0.7058, 12821.1),
    (20, "Popotla",             0.5614, 7828.1),
    (21, "Cuitláhuac",          0.7933, 13358.4),
    (22, "Tacuba",              0.7445, 28770.6),
    (23, "Panteones",           1.5453, 10287.5),
    (24, "Cuatro Caminos",      1.3559, 82516.2),
]

df_base_via = pd.DataFrame(_datos_l2, columns=["orden", "estacion", "distancia_tramo_km", "afluencia_base_doc"])
df_base_via["distancia_acum_km"] = df_base_via["distancia_tramo_km"].cumsum().round(3)
df_base_via["tramo"] = [
    f"Inicio ({df_base_via.loc[0, 'estacion']})"
    if i == 0
    else f"{df_base_via.loc[i-1, 'estacion']} -> {df_base_via.loc[i, 'estacion']}"
    for i in range(len(df_base_via))
]

ESCENARIOS_VIA = {
    "Operación normal": {
        "red_vel": 0.00, "freno_cero": False, "extra_tramo_min": 0.0,
        "restablecer_min": 0, "mult_afl": 1.00,
    },
    "Afluencia alta / saturación": {
        "red_vel": 0.12, "freno_cero": False, "extra_tramo_min": 0.5,
        "restablecer_min": 0, "mult_afl": 1.25,
    },
    "Lluvia / piso mojado": {
        "red_vel": 0.25, "freno_cero": False, "extra_tramo_min": 0.6,
        "restablecer_min": 20, "mult_afl": 1.12,
    },
    "Marcha lenta / revisión": {
        "red_vel": 0.35, "freno_cero": False, "extra_tramo_min": 1.2,
        "restablecer_min": 20, "mult_afl": 1.10,
    },
    "Falla eléctrica": {
        "red_vel": 0.65, "freno_cero": False, "extra_tramo_min": 2.0,
        "restablecer_min": 30, "mult_afl": 1.00,
    },
    "Altercado / incidente en andén o tren": {
        "red_vel": 0.40, "freno_cero": False, "extra_tramo_min": 1.8,
        "restablecer_min": 6, "mult_afl": 1.20,
    },
    "Detención temporal en línea": {
        "red_vel": 1.00, "freno_cero": True, "extra_tramo_min": 3.0,
        "restablecer_min": 30, "mult_afl": 1.00,
    },
}

CONEXIONES_L2 = {
    "Tasqueña": ["Tren Ligero", "CETRAM Sur"],
    "Ermita": ["Línea 12", "Trolebús Elevado"],
    "Xola": ["Metrobús L2"],
    "Viaducto": ["Metrobús L2"],
    "Chabacano": ["Línea 8", "Línea 9"],
    "San Antonio Abad": ["Metrobús L2"],
    "Pino Suárez": ["Línea 1", "Metrobús L4"],
    "Zócalo/Tenochtitlan": ["Centro Histórico", "Caminata Pino Suárez"],
    "Allende": ["Centro Histórico"],
    "Bellas Artes": ["Línea 8", "Metrobús L4"],
    "Hidalgo": ["Línea 3", "Metrobús L4 / L7"],
    "Revolución": ["Metrobús L1"],
    "San Cosme": ["Circuito / Transporte local"],
    "Normal": ["Transporte local"],
    "Colegio Militar": ["Transporte local"],
    "Popotla": ["Transporte local"],
    "Cuitláhuac": ["Transporte local"],
    "Tacuba": ["Línea 7", "CETRAM"],
    "Panteones": ["CETRAM / Transporte local"],
    "Cuatro Caminos": ["CETRAM", "Rutas Edomex"],
}

ESTACIONES_L2 = df_base_via["estacion"].tolist()


def _calc_via(nombre_esc, convoys, vel_base, tasa_pct, pico_pct, sent_crit, k_susp):
    cfg = ESCENARIOS_VIA.get(nombre_esc, ESCENARIOS_VIA["Operación normal"])
    vel_ef = 0.0 if cfg["freno_cero"] else round(vel_base * (1.0 - cfg["red_vel"]), 2)
    factor_conv = min(1.0, max(convoys, 1) / 17.0)
    freq_ef = round(FREQ_BASE_REF * factor_conv, 2)
    intervalo_min = round(60.0 / max(freq_ef, 0.1), 2)
    tasa = tasa_pct / 100.0
    f_pico = pico_pct / 100.0

    df_s = df_base_via.copy()
    afl_base = df_s["afluencia_base_doc"].fillna(0).to_numpy(dtype=float)
    df_s["afluencia_sim"] = np.round(afl_base * cfg["mult_afl"], 1)

    tiempos = [0.0]
    for d_km in df_s["distancia_tramo_km"].astype(float).tolist()[1:]:
        if vel_ef <= 0.0:
            t_tr = T_PARADA_MIN + cfg["extra_tramo_min"]
        else:
            t_tr = ((d_km / vel_ef) * 60.0) + T_PARADA_MIN + cfg["extra_tramo_min"]
        tiempos.append(round(t_tr, 2))

    df_s["tiempo_tramo_min"] = tiempos
    df_s["tiempo_acum_min"] = np.cumsum(tiempos).round(2)

    carga_acum = np.cumsum(df_s["afluencia_sim"].to_numpy(dtype=float))
    flujo_pico = carga_acum * f_pico * sent_crit
    pax_por_tren = flujo_pico / max(freq_ef, 0.1)

    df_s["pax_por_tren"] = np.round(pax_por_tren, 1)
    df_s["saturacion_pct"] = np.round((pax_por_tren / CAPACIDAD_TREN) * 100.0, 1)
    df_s["presion_bar"] = np.round((pax_por_tren * PESO_PAX_T) / max(k_susp, 0.1), 2)

    suma_base = float(afl_base.sum())
    return {
        "cfg": cfg,
        "df": df_s,
        "vel_ef": vel_ef,
        "freq_ef": freq_ef,
        "intervalo_min": intervalo_min,
        "dist_total": float(df_s["distancia_acum_km"].iloc[-1]),
        "tiempo_total": float(df_s["tiempo_acum_min"].iloc[-1]),
        "sat_max": float(df_s["saturacion_pct"].max()),
        "pres_max": float(df_s["presion_bar"].max()),
        "est_critica": str(df_s.loc[df_s["saturacion_pct"].idxmax(), "estacion"]),
        "suma_base": suma_base,
        "proy_2027": suma_base * ((1.0 + tasa) ** 1),
        "proy_2028": suma_base * ((1.0 + tasa) ** 2),
        "proy_2029": suma_base * ((1.0 + tasa) ** 3),
    }

# ===================== LOGO =====================
def _quitar_fondo_blanco_via(img_rgba, max_dim=800):
    arr = np.array(img_rgba.convert("RGBA"), dtype=np.float32)
    r, g, b, a = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2], arr[:, :, 3]
    luminancia = (r + g + b) / 3.0
    max_diff = np.maximum(np.maximum(np.abs(r - g), np.abs(g - b)), np.abs(r - b))
    es_fondo = (luminancia > 214.0) & (max_diff < 24.0)
    alfa_fondo = np.clip((250.0 - luminancia) / 34.0, 0.0, 1.0) * 255.0
    nueva_alfa = np.where(es_fondo, np.minimum(a, alfa_fondo), a)
    visible = nueva_alfa > 12.0
    if np.any(visible):
        ys, xs = np.where(visible)
        y0, y1 = max(0, ys.min() - 6), min(arr.shape[0], ys.max() + 7)
        x0, x1 = max(0, xs.min() - 6), min(arr.shape[1], xs.max() + 7)
        arr = arr[y0:y1, x0:x1]
        nueva_alfa = nueva_alfa[y0:y1, x0:x1]
    arr[:, :, 3] = nueva_alfa
    img_limpia = Image.fromarray(arr.astype(np.uint8))
    if max(img_limpia.size) > max_dim:
        img_limpia.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img_limpia.save(buf, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


NOMBRE_LOGO_VIA = "Logo Via.jpeg"


def _buscar_logo_local():
    """Busca primero 'Logo Via.jpeg' en la raíz del repo (carpeta de este archivo y carpeta de trabajo);
    si no está, cualquier imagen con 'logo' en el nombre."""
    carpetas = []
    try:
        carpetas.append(str(Path(__file__).resolve().parent))
    except NameError:
        pass
    carpetas += [".", "/mount/src"]
    for carpeta in carpetas:
        ruta_exacta = os.path.join(carpeta, NOMBRE_LOGO_VIA)
        if os.path.isfile(ruta_exacta):
            return ruta_exacta
    for carpeta in carpetas:
        if not os.path.isdir(carpeta):
            continue
        for ruta in sorted(glob.glob(os.path.join(carpeta, "*"))):
            nombre = os.path.basename(ruta).lower()
            if "logo" in nombre and nombre.endswith((".jpg", ".jpeg", ".png", ".webp")):
                return ruta
    return None


@st.cache_data(show_spinner=False)
def _cargar_logo_desde_ruta(ruta):
    with Image.open(ruta) as _im_logo:
        return _quitar_fondo_blanco_via(_im_logo)


@st.cache_data(show_spinner=False)
def _cargar_logo_desde_bytes(datos):
    with Image.open(io.BytesIO(datos)) as _im_logo:
        return _quitar_fondo_blanco_via(_im_logo)


LOGO_VIA_B64 = None
_ruta_logo = _buscar_logo_local()
if _ruta_logo:
    try:
        LOGO_VIA_B64 = _cargar_logo_desde_ruta(_ruta_logo)
    except Exception as _e:
        st.warning(f"⚠️ No se pudo cargar el logo, se usa el encabezado de texto: {_e}")
if LOGO_VIA_B64 is None and st.session_state.get("logo_subido_b64"):
    LOGO_VIA_B64 = st.session_state["logo_subido_b64"]


# ===================== DASHBOARD FINAL =====================
try:
    from zoneinfo import ZoneInfo
    TZ_CDMX = ZoneInfo("America/Mexico_City")
except Exception:
    TZ_CDMX = timezone(timedelta(hours=-6))

for _nombre_esc, _cfg_esc in ESCENARIOS_VIA.items():
    if isinstance(_cfg_esc, dict):
        _cfg_esc.setdefault("freno_cero", False)
        _cfg_esc.setdefault("red_vel", 0.0)
        _cfg_esc.setdefault("extra_tramo_min", 0.0)
        _cfg_esc.setdefault("restablecer_min", 0)
        _cfg_esc.setdefault("mult_afl", 1.0)


def _md(html):
    """Renderiza HTML con st.markdown. Se compacta en una sola línea para que Markdown
    no lo interprete como bloque de código por la indentación."""
    plano = " ".join(ln.strip() for ln in str(html).splitlines() if ln.strip())
    st.markdown(plano, unsafe_allow_html=True)


def _html_logo_via(tema="oscuro"):
    if LOGO_VIA_B64:
        estilo_img = "max-width:100%;max-height:100%;object-fit:contain;display:block;image-rendering:-webkit-optimize-contrast;"
        if tema == "oscuro":
            return f"""
            <div style="display:flex;align-items:center;gap:12px;">
                <div style="width:82px;height:82px;border-radius:16px;background:radial-gradient(circle,rgba(255,255,255,0.96) 0%,rgba(255,255,255,0.78) 65%,rgba(255,255,255,0.0) 100%);display:flex;align-items:center;justify-content:center;padding:4px;flex-shrink:0;">
                    <img src="{LOGO_VIA_B64}" alt="Logo V.Í.A" style="{estilo_img}"/>
                </div>
                <div>
                    <div style="font-size:16px;font-weight:900;letter-spacing:1.4px;color:#ffffff;line-height:1.05;">V.Í.A</div>
                    <div style="font-size:10px;font-weight:700;color:#e0f2fe;line-height:1.25;margin-top:3px;">Visualización de Información de Alertas</div>
                </div>
            </div>
            """
        return f"""
        <div style="display:flex;align-items:center;gap:12px;">
            <div style="width:78px;height:78px;display:flex;align-items:center;justify-content:center;flex-shrink:0;">
                <img src="{LOGO_VIA_B64}" alt="Logo V.Í.A" style="{estilo_img}"/>
            </div>
            <div>
                <div style="font-size:16px;font-weight:900;letter-spacing:1.2px;color:#0f172a;line-height:1.05;">V.Í.A · ANALÍTICA</div>
                <div style="font-size:10.5px;font-weight:600;color:#475569;line-height:1.25;margin-top:3px;">Visualización de Información de Alertas · L2</div>
            </div>
        </div>
        """
    return """
    <div style="display:flex;align-items:center;gap:8px;">
        <span style="font-size:15px;font-weight:900;letter-spacing:1.5px;">V.Í.A</span>
        <span style="font-size:10px;opacity:0.85;">Línea 2 · Simulador</span>
    </div>
    """


def _colores_vagon_svg(sat_v):
    if sat_v < 65:
        return "#14532d", "#22c55e", "#bbf7d0"
    elif sat_v < 90:
        return "#78350f", "#f59e0b", "#fef08a"
    return "#7f1d1d", "#ef4444", "#fecaca"


def _badge_estado(sat_v):
    if sat_v < 65:
        return "Cómodo", "#14532d", "#bbf7d0"
    elif sat_v < 100:
        return "Concurrido", "#78350f", "#fde68a"
    return "Convoys llenos", "#7f1d1d", "#fecaca"


def _hora_llegada(base_dt, mins):
    if mins is None:
        return "—"
    return (base_dt + timedelta(minutes=float(mins))).strftime("%H:%M")


def _render_tren_svg(sat_vagones, vagon_recom, vagon_lleno, sat_norte):
    x_start = 18
    w_car = 78
    gap = 12
    y_top = 26
    h_car = 54
    total_w = x_start * 2 + 9 * w_car + 8 * gap

    partes = [
        f'<line x1="10" y1="{y_top + h_car + 13}" x2="{total_w - 10}" y2="{y_top + h_car + 13}" stroke="#334155" stroke-width="3" stroke-linecap="round"/>',
        f'<line x1="10" y1="{y_top + h_car + 17}" x2="{total_w - 10}" y2="{y_top + h_car + 17}" stroke="#1e293b" stroke-width="2" stroke-dasharray="6,4"/>',
    ]

    for idx, sv in enumerate(sat_vagones):
        num_v = idx + 1
        x = x_start + idx * (w_car + gap)
        fill_c, stroke_c, txt_c = _colores_vagon_svg(sv)
        es_lleno = sv >= 100.0
        clase_vagon = ' class="via-vagon-lleno"' if es_lleno else ""

        if idx < 8:
            partes.append(f'<rect x="{x + w_car}" y="{y_top + 20}" width="{gap}" height="12" rx="3" fill="#475569" stroke="#1e293b" stroke-width="1"/>')

        if num_v == vagon_lleno and sat_norte >= 85:
            clase_lbl = ' class="via-vagon-lleno"' if es_lleno else ""
            partes.append(f'<text{clase_lbl} x="{x + w_car/2:.1f}" y="14" text-anchor="middle" fill="#fca5a5" font-size="10" font-weight="800">▲ LLENO</text>')
        elif num_v == vagon_recom:
            partes.append(f'<text x="{x + w_car/2:.1f}" y="14" text-anchor="middle" fill="#86efac" font-size="10" font-weight="800">▼ MEJOR</text>')

        partes.append(f'<g{clase_vagon}>')
        if num_v == 1:
            path_d = (
                f"M {x+14},{y_top} L {x+w_car-6},{y_top} Q {x+w_car},{y_top} {x+w_car},{y_top+6} "
                f"L {x+w_car},{y_top+h_car-6} Q {x+w_car},{y_top+h_car} {x+w_car-6},{y_top+h_car} "
                f"L {x+12},{y_top+h_car} Q {x},{y_top+h_car-4} {x},{y_top+h_car-16} "
                f"L {x},{y_top+14} Q {x},{y_top+2} {x+14},{y_top} Z"
            )
            partes.append(f'<path d="{path_d}" fill="{fill_c}" stroke="{stroke_c}" stroke-width="2.2"/>')
            partes.append(f'<rect x="{x+5}" y="{y_top+10}" width="12" height="16" rx="3" fill="#0f172a" stroke="#94a3b8" stroke-width="1.2"/>')
            partes.append(f'<circle cx="{x+3}" cy="{y_top+38}" r="3.5" fill="#fef08a"/>')
            win_x0, win_w, win_gap, num_win = x + 22, 13, 4, 3
        else:
            partes.append(f'<rect x="{x}" y="{y_top}" width="{w_car}" height="{h_car}" rx="7" fill="{fill_c}" stroke="{stroke_c}" stroke-width="2"/>')
            win_x0, win_w, win_gap, num_win = x + 8, 13, 5, 4

        partes.append(f'<rect x="{x+4}" y="{y_top+4}" width="{w_car-8}" height="3" rx="1.5" fill="{stroke_c}" opacity="0.7"/>')
        for w_i in range(num_win):
            wx = win_x0 + w_i * (win_w + win_gap)
            partes.append(f'<rect x="{wx}" y="{y_top+10}" width="{win_w}" height="12" rx="2.5" fill="#0f172a" opacity="0.78" stroke="{stroke_c}" stroke-width="0.9"/>')

        cx = x + w_car / 2 + (4 if num_v == 1 else 0)
        partes.append(f'<text x="{cx:.1f}" y="{y_top+37}" text-anchor="middle" fill="#f8fafc" font-size="11" font-weight="800">V{num_v}</text>')
        partes.append(f'<text x="{cx:.1f}" y="{y_top+49}" text-anchor="middle" fill="{txt_c}" font-size="11" font-weight="900">{sv:.0f}%</text>')
        partes.append(f'<circle cx="{x+18}" cy="{y_top+h_car+6}" r="5.5" fill="#1e293b" stroke="#94a3b8" stroke-width="1.5"/>')
        partes.append(f'<circle cx="{x+w_car-16}" cy="{y_top+h_car+6}" r="5.5" fill="#1e293b" stroke="#94a3b8" stroke-width="1.5"/>')
        partes.append("</g>")

    return f'<svg viewBox="0 0 {total_w} {y_top + h_car + 24}" style="width:100%;height:auto;display:block;">{"".join(partes)}</svg>'


def _mini_tren_convoy_svg(sat_pct, num_convoy, es_lleno):
    fill_c, stroke_c, txt_c = _colores_vagon_svg(sat_pct)
    clase_parpadeo = ' class="via-vagon-lleno"' if es_lleno else ""
    partes = [
        f'<g{clase_parpadeo}>',
        f'<path d="M 10,8 L 36,8 Q 40,8 40,12 L 40,34 Q 40,38 36,38 L 10,38 Q 4,38 4,30 L 4,14 Q 4,8 10,8 Z" fill="{fill_c}" stroke="{stroke_c}" stroke-width="2"/>',
        '<rect x="8" y="13" width="7" height="10" rx="2" fill="#0f172a" stroke="#94a3b8" stroke-width="0.9"/>',
        '<circle cx="4" cy="28" r="2.3" fill="#fef08a"/>',
        f'<rect x="44" y="8" width="34" height="30" rx="5" fill="{fill_c}" stroke="{stroke_c}" stroke-width="1.8"/>',
        '<rect x="49" y="13" width="8" height="7" rx="1.5" fill="#0f172a" opacity="0.75"/>',
        '<rect x="63" y="13" width="8" height="7" rx="1.5" fill="#0f172a" opacity="0.75"/>',
        f'<rect x="82" y="8" width="34" height="30" rx="5" fill="{fill_c}" stroke="{stroke_c}" stroke-width="1.8"/>',
        '<rect x="87" y="13" width="8" height="7" rx="1.5" fill="#0f172a" opacity="0.75"/>',
        '<rect x="101" y="13" width="8" height="7" rx="1.5" fill="#0f172a" opacity="0.75"/>',
        '<line x1="3" y1="42" x2="118" y2="42" stroke="#334155" stroke-width="2"/>',
        f'<text x="61" y="32" text-anchor="middle" fill="{txt_c}" font-size="10.5" font-weight="900">C{num_convoy:02d} · {sat_pct:.0f}%</text>',
        '</g>',
    ]
    return f'<svg viewBox="0 0 122 46" style="width:126px;height:auto;display:block;flex-shrink:0;">{"".join(partes)}</svg>'


def _fila_convoy_ordenada_html(item, cfg):
    _, bar_c, _ = _colores_vagon_svg(item["sat_pct"])
    if cfg["freno_cero"]:
        bar_c = "#ef4444"
    es_lleno = item["sat_pct"] >= 100.0
    tren_svg = _mini_tren_convoy_svg(item["sat_pct"], item["num_c"], es_lleno)
    badge_lleno = ' <span style="background:#7f1d1d;color:#fecaca;padding:1px 6px;border-radius:999px;font-size:9.5px;font-weight:800;">SATURADO</span>' if es_lleno else ""

    return f"""
    <div style="display:grid;grid-template-columns:134px 1fr 205px;align-items:center;gap:12px;background:#0f172a;border:1px solid #1e293b;border-radius:10px;padding:8px 12px;">
        <div>{tren_svg}</div>
        <div style="min-width:0;">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:4px;">
                <span style="font-size:12px;font-weight:800;color:#f8fafc;"><b>C-{item["num_c"]:02d}</b> · {item["origen_term"]} → <b>{item["terminal"]}</b> · <span style="color:#38bdf8;">{item["est_cercana"]}</span>{badge_lleno}</span>
                <span style="font-size:11px;font-weight:800;color:#e2e8f0;">Recorrido: {item["pos_pct"]:.0f}%</span>
            </div>
            <div style="position:relative;height:8px;background:#1e293b;border-radius:999px;overflow:hidden;">
                <div style="width:{item["pos_pct"]:.1f}%;height:100%;background:linear-gradient(90deg,#0284c7,{bar_c});border-radius:999px;"></div>
            </div>
            <div style="display:flex;justify-content:space-between;font-size:9.5px;color:#64748b;margin-top:2px;">
                <span>Salida: {item["hora_salida_str"]}</span>
                <span>{item["detalle_intervalo"]}</span>
                <span>Term.: {item["hora_llegada_str"]}</span>
            </div>
        </div>
        <div style="text-align:right;border-left:1px solid #1e293b;padding-left:10px;">
            <div style="font-size:11px;font-weight:800;color:#f8fafc;">{item["estado_txt"]}</div>
            <div style="font-size:10.5px;color:#cbd5e1;margin-top:2px;">{item["hora_txt"]}</div>
            <div style="font-size:10px;color:#94a3b8;margin-top:1px;">Sat: <b style="color:#f8fafc;">{item["sat_pct"]:.0f}%</b></div>
        </div>
    </div>
    """


# ===================== ESTADO Y CALLBACKS (reemplazan a .observe / .on_click) =====================
FRANJA_VALLE = "Moderado (valle)"
FRANJA_PICO_AM = "Hora pico mañana (07:00-09:30)"
FRANJA_PICO_PM = "Hora pico tarde (18:00-20:30)"
FRANJA_MANUAL = "Manual"
OPCIONES_FRANJA = [FRANJA_VALLE, FRANJA_PICO_AM, FRANJA_PICO_PM, FRANJA_MANUAL]
OPCIONES_ORDEN = ["Secuencia (C-01, C-02...)", "Próxima a terminal"]
OPCIONES_SENTIDO = ["→ Cuatro Caminos", "→ Tasqueña"]

_DEFAULTS = {
    "est_via": "Pino Suárez" if "Pino Suárez" in ESTACIONES_L2 else ESTACIONES_L2[0],
    "esc_via": "Operación normal",
    "franja_via": FRANJA_VALLE,
    "audio_on": True,
    "hora_inicio_op": 6,
    "orden_conv": OPCIONES_ORDEN[0],
    "sentido_interior": OPCIONES_SENTIDO[0],
    "offset_pico": 0,
    "hora_man": 8,
    "min_man": 15,
    "conv_via": 17,
    "vel_via": 35.0,
    "pico_via": 18.0,
    "sent_via": 0.65,
    "ksusp_via": 6.5,
    "tasa_via": 3.0,
    "pico_anchor": None,
    "snd_proxi": False,
    "snd_esc": False,
}
for _k, _v in _DEFAULTS.items():
    st.session_state.setdefault(_k, _v)


def _hora_cdmx_actual():
    return datetime.now(TZ_CDMX)


def _hora_pico_calculada(franja, offset_min):
    if franja == "Hora pico mañana (07:00-09:30)":
        base_min = 7 * 60 + int(offset_min)
    elif franja == "Hora pico tarde (18:00-20:30)":
        base_min = 18 * 60 + int(offset_min)
    else:
        return None
    return (base_min // 60) % 24, base_min % 60


def _on_offset_change():
    st.session_state["pico_anchor"] = time.time()


def _aplicar_franja():
    franja = st.session_state["franja_via"]
    if franja == FRANJA_PICO_AM:
        st.session_state["offset_pico"] = 0
        st.session_state["pico_anchor"] = time.time()
        st.session_state["pico_via"] = 30.0
        st.session_state["conv_via"] = 15
    elif franja == FRANJA_PICO_PM:
        st.session_state["offset_pico"] = 0
        st.session_state["pico_anchor"] = time.time()
        st.session_state["pico_via"] = 34.0
        st.session_state["conv_via"] = 14
    elif franja == FRANJA_MANUAL:
        st.session_state["pico_anchor"] = None
    else:
        st.session_state["pico_anchor"] = None
        st.session_state["pico_via"] = 14.0
        st.session_state["conv_via"] = 17
    st.session_state["snd_proxi"] = True


def _volver_hora_normal():
    st.session_state["pico_anchor"] = None
    st.session_state["franja_via"] = FRANJA_VALLE
    st.session_state["pico_via"] = 14.0
    st.session_state["conv_via"] = 17


def _on_cambio_estacion():
    st.session_state["snd_proxi"] = True


def _on_cambio_escenario():
    st.session_state["snd_esc"] = True


def _on_probar_tono():
    st.session_state["snd_proxi"] = True
    st.session_state["snd_esc"] = True


def actualizar_dashboard_via(tab_user, tab_conv, tab_int, tab_back):
    S = st.session_state

    UMBRAL_COMODO = 65.0
    UMBRAL_SATURADO = 100.0
    FACTOR_SENTIDO_OPUESTO = 0.78

    est_sel = S["est_via"]
    esc_sel = S["esc_via"]
    franja_sel = S["franja_via"]
    convoys = int(S["conv_via"])
    vel_base = float(S["vel_via"])
    pico_pct = float(S["pico_via"])
    sent_crit = float(S["sent_via"])
    k_susp = float(S["ksusp_via"])
    tasa_pct = float(S["tasa_via"])
    audio_on = bool(S["audio_on"])
    hora_ini_h = int(S["hora_inicio_op"])
    modo_orden = S["orden_conv"]
    sentido_int = S["sentido_interior"]
    offset_pico = int(S.get("offset_pico", 0))
    hora_man = int(S.get("hora_man", 8))
    min_man = int(S.get("min_man", 15))
    pico_anchor_ts = S.get("pico_anchor")

    sim = _calc_via(esc_sel, convoys, vel_base, tasa_pct, pico_pct, sent_crit, k_susp)
    cfg = sim["cfg"]
    df_s = sim["df"]
    vel_ef = float(sim["vel_ef"])
    intervalo_min = float(sim["intervalo_min"])
    tiempo_total_min = float(sim["tiempo_total"])

    cdmx_now = _hora_cdmx_actual()
    uid = "via_reloj"

    hm_pico = _hora_pico_calculada(franja_sel, offset_pico)
    if hm_pico is not None:
        h_p, m_p = hm_pico
        elapsed_s = int(time.time() - pico_anchor_ts) if pico_anchor_ts is not None else 0
        base_dt = cdmx_now.replace(hour=h_p, minute=m_p, second=0, microsecond=0) + timedelta(seconds=elapsed_s)
        hora_mostrada = base_dt.strftime("%H:%M:%S")
        etiqueta_reloj = f"Pico · {h_p:02d}:{m_p:02d} (+{offset_pico}m)"
        js_mode = f"'pico', {h_p}, {m_p}, {elapsed_s}"
    elif franja_sel == "Manual":
        base_dt = cdmx_now.replace(hour=hora_man, minute=min_man, second=0, microsecond=0)
        hora_mostrada = base_dt.strftime("%H:%M:%S")
        etiqueta_reloj = "Aproximado manual"
        js_mode = f"'manual', {hora_man}, {min_man}, 0"
    else:
        base_dt = cdmx_now
        hora_mostrada = base_dt.strftime("%H:%M:%S")
        etiqueta_reloj = "Hora normal · CDMX"
        js_mode = "'cdmx', 0, 0, 0"

    idx_est = int(df_s.index[df_s["estacion"] == est_sel][0])
    fila = df_s.loc[idx_est]
    dist_tramo = float(fila["distancia_tramo_km"]) if idx_est > 0 else 0.65
    sat_norte = float(fila["saturacion_pct"])
    sat_sur = round(max(10.0, sat_norte * FACTOR_SENTIDO_OPUESTO), 1)
    presion_est = float(fila["presion_bar"])

    extra_anden_min = (0.8 if sat_norte >= UMBRAL_SATURADO else (0.4 if sat_norte >= 80.0 else 0.0)) + (0.5 if "pico" in franja_sel.lower() else 0.0)
    esc_low = esc_sel.lower()
    es_altercado = ("altercado" in esc_low) or ("incidente" in esc_low) or ("pelea" in esc_low)
    es_escenario_especial = ("normal" not in esc_low) or ("lluvia" in esc_low) or es_altercado or cfg["freno_cero"] or cfg["red_vel"] > 0
    va_lento = cfg["freno_cero"] or cfg["red_vel"] > 0 or intervalo_min >= 5.0 or vel_ef < 25.0 or extra_anden_min >= 0.8

    if cfg["freno_cero"]:
        t1_n = t2_n = t1_s = t2_s = "DETENIDO"
        h1_n = h2_n = h1_s = h2_s = "—"
        col_t = "#f87171"
        proximidad_pct = 0
        etiqueta_proxi = "Sin avance en el tramo"
    else:
        base_tramo = ((dist_tramo / max(vel_ef, 0.5)) * 60.0) + (cfg["extra_tramo_min"] if cfg["red_vel"] > 0 else 0.0) + extra_anden_min
        eta1_n = round(base_tramo, 1)
        eta2_n = round(eta1_n + intervalo_min + (0.4 if (cfg["red_vel"] > 0 and sat_norte >= 90) else 0.0), 1)
        delta_s = 0.4 if cfg["red_vel"] > 0 else 0.3
        eta1_s = round(eta1_n + delta_s, 1)
        eta2_s = round(eta2_n + delta_s, 1)
        t1_n, t2_n = f"~{eta1_n} min", f"~{eta2_n} min"
        t1_s, t2_s = f"~{eta1_s} min", f"~{eta2_s} min"
        h1_n, h2_n = _hora_llegada(base_dt, eta1_n), _hora_llegada(base_dt, eta2_n)
        h1_s, h2_s = _hora_llegada(base_dt, eta1_s), _hora_llegada(base_dt, eta2_s)
        col_t = "#fbbf24" if cfg["red_vel"] > 0 else "#4ade80"
        proximidad_pct = int(np.clip(round((1.0 - min(eta1_n, 6.0) / 6.5) * 100), 12, 98))
        etiqueta_proxi = "En aproximación al andén" if eta1_n <= 1.8 else f"En ruta ({dist_tramo:.2f} km)"

    if cfg["freno_cero"]:
        alerta_bg, alerta_br, alerta_fg = "#450a0a", "#ef4444", "#fecaca"
        alerta_txt = f"🚨 <b>Alerta en andén ({esc_sel}):</b> El servicio se va a demorar; avance detenido (reanuda aprox. en {cfg['restablecer_min']} min). Usa alternativas."
    elif es_altercado:
        alerta_bg, alerta_br, alerta_fg = "#450a0a", "#f97316", "#fed7aa"
        alerta_txt = f"⚠️🚨 <b>Alerta por altercado en andén ({est_sel}):</b> Se va a demorar el paso y ascenso de trenes (~{cfg['extra_tramo_min']:.1f} min extra · llega en {t1_n} / ~{h1_n}). Mantén precaución y considera alternativa."
    elif sat_norte >= UMBRAL_SATURADO and va_lento:
        alerta_bg, alerta_br, alerta_fg = "#450a0a", "#f87171", "#fecaca"
        alerta_txt = f"🚇⏱️ <b>Alerta de demora y saturación ({sat_norte:.0f}%):</b> El tren se va a demorar; siguiente en {t1_n} (~{h1_n}). Repliégate o toma alternativa."
    elif sat_norte >= UMBRAL_SATURADO:
        alerta_bg, alerta_br, alerta_fg = "#450a0a", "#f87171", "#fecaca"
        alerta_txt = f"🚇 <b>Convoys llenos ({sat_norte:.0f}%):</b> Repliégate a vagones con menor carga o espera el siguiente ({t2_n} · ~{h2_n})."
    elif "lluvia" in esc_low:
        alerta_bg, alerta_br, alerta_fg = "#172554", "#60a5fa", "#dbeafe"
        alerta_txt = f"🌧️ <b>Aviso de demora por lluvia:</b> El trayecto se va a tardar más ({vel_ef} km/h) · Llega en {t1_n} (~{h1_n})."
    elif va_lento:
        alerta_bg, alerta_br, alerta_fg = "#451a03", "#f59e0b", "#fde68a"
        alerta_txt = f"⏱️ <b>Aviso de demora ({esc_sel}):</b> El servicio se va a retrasar · Llega en {t1_n} (~{h1_n}) · Cada ~{intervalo_min} min."
    elif sat_norte >= 85.0:
        alerta_bg, alerta_br, alerta_fg = "#451a03", "#fbbf24", "#fde68a"
        alerta_txt = f"⚠️ <b>Afluencia alta ({sat_norte:.0f}%):</b> Siguiente en {t1_n} (~{h1_n}). Busca vagones menos cargados."
    else:
        alerta_bg, alerta_br, alerta_fg = "#052e16", "#22c55e", "#bbf7d0"
        alerta_txt = f"✅ <b>A tiempo:</b> Siguiente metro en {t1_n} (~{h1_n}) · Ocupación {sat_norte:.0f}%."

    if cfg["freno_cero"]:
        aviso_demora_anden_html = f"""
        <div class="via-alerta-pulso" style="background:#450a0a;border:1px solid #ef4444;color:#fecaca;padding:8px 12px;border-radius:10px;font-size:11.5px;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
            <span><b>AVISO DE DEMORA EN ANDÉN:</b> Trenes detenidos en línea. Se estima demora de ~{cfg['restablecer_min']} min.</span>
            <span style="background:#7f1d1d;padding:2px 8px;border-radius:999px;font-size:10px;font-weight:800;">DEMORA ACTIVA</span>
        </div>
        """
    elif es_altercado or va_lento or sat_norte >= 85.0:
        motivo_demora = "altercado/incidente" if es_altercado else ("marcha lenta o lluvia" if va_lento else "alta afluencia")
        aviso_demora_anden_html = f"""
        <div class="via-alerta-pulso" style="background:#431407;border:1px solid #fb923c;color:#ffedd5;padding:8px 12px;border-radius:10px;font-size:11.5px;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
            <span><b>AVISO DE DEMORA EN ANDÉN:</b> Se va a demorar el servicio en <b>{est_sel}</b> por <b>{motivo_demora}</b>. Siguiente llegada estimada: <b>{t1_n}</b> (~{h1_n}).</span>
            <span style="background:#9a3412;padding:2px 8px;border-radius:999px;font-size:10px;font-weight:800;">POSIBLE RETRASO</span>
        </div>
        """
    else:
        aviso_demora_anden_html = ""

    sat_base_tren = sat_norte if "Cuatro Caminos" in sentido_int else sat_sur
    perfiles = [0.80, 0.90, 1.02, 1.12, 1.18, 1.12, 1.02, 0.90, 0.82]
    sat_vagones = [round(max(10.0, sat_base_tren * p), 1) for p in perfiles]
    idx_lleno = int(np.argmax(sat_vagones))
    idx_recom = int(np.argmin(sat_vagones))
    vagon_lleno, vagon_recom = idx_lleno + 1, idx_recom + 1
    hay_vagones_llenos = any(sv >= UMBRAL_SATURADO for sv in sat_vagones)

    if vagon_recom <= 3:
        zona_txt = f"delanteros (<b>V{vagon_recom}</b>)"
    elif vagon_recom >= 7:
        zona_txt = f"traseros (<b>V{vagon_recom}</b>)"
    else:
        zona_txt = f"centrales (<b>V{vagon_recom}</b>)"

    if cfg["freno_cero"]:
        repliegue_corto = f"<b>Aviso a bordo:</b> Tren detenido en ruta. Prepárate para bajar o buscar alternativa al llegar a {est_sel}."
    elif es_altercado:
        repliegue_corto = f"<b>Aviso por altercado / demora:</b> Avance lento por incidente operativo; se va a demorar la llegada a la terminal. Mantente atento a indicaciones."
    elif sat_base_tren >= 85.0:
        repliegue_corto = f"<b>Aviso de ocupación:</b> El convoy viene cargado; evita <b>V{vagon_lleno}</b> ({sat_vagones[idx_lleno]:.0f}%) y muévete hacia vagones {zona_txt}."
    else:
        repliegue_corto = f"<b>Aviso de ocupación:</b> Ocupación moderada en el tren; vagones {zona_txt} cuentan con mayor espacio."

    tren_svg = _render_tren_svg(sat_vagones, vagon_recom, vagon_lleno, sat_base_tren)
    chips_alt = "".join([
        f'<span style="background:#1e293b;border:1px solid #334155;color:#e2e8f0;padding:3px 10px;border-radius:999px;font-size:11px;font-weight:700;">{c}</span>'
        for c in CONEXIONES_L2.get(est_sel, ["Transporte local"])
    ])
    b1_txt, b1_fg, b1_bg = _badge_estado(sat_norte)
    b2_txt, b2_fg, b2_bg = _badge_estado(sat_sur)

    clase_b1 = " via-vagon-lleno" if sat_norte >= UMBRAL_SATURADO else ""
    clase_b2 = " via-vagon-lleno" if sat_sur >= UMBRAL_SATURADO else ""
    clase_alerta = " via-alerta-pulso" if (es_escenario_especial or sat_norte >= UMBRAL_SATURADO) else ""

    tocar_proxi = audio_on and bool(S.get("snd_proxi", False))
    tocar_esc = audio_on and (bool(S.get("snd_esc", False)) or (es_escenario_especial and bool(S.get("snd_proxi", False))))
    S["snd_proxi"] = False
    S["snd_esc"] = False

    js_audio_flags = f"{{ on: {'true' if audio_on else 'false'}, proxi: {'true' if tocar_proxi else 'false'}, esc: {'true' if tocar_esc else 'false'}, crit: {'true' if (cfg['freno_cero'] or es_altercado) else 'false'} }}"

    estilos_anim = """
    <style>
    @keyframes viaPulsoLleno {
        0%, 100% { opacity: 1; filter: drop-shadow(0 0 0px rgba(239,68,68,0)); }
        50% { opacity: 0.42; filter: drop-shadow(0 0 7px rgba(248,113,113,0.85)); }
    }
    @keyframes viaAlertaSuave {
        0%, 100% { transform: translateY(0px); }
        50% { transform: translateY(-1.5px); }
    }
    .via-vagon-lleno { animation: viaPulsoLleno 1.05s ease-in-out infinite; }
    .via-alerta-pulso { animation: viaAlertaSuave 1.6s ease-in-out infinite; }
    </style>
    """

    with tab_user:
        _md(f"""
        {estilos_anim}
        <div style="font-family:'Segoe UI',Arial,sans-serif;width:100%;max-width:880px;box-sizing:border-box;background:#090e1a;color:#f8fafc;border-radius:16px;border:1px solid #1e293b;overflow:hidden;box-shadow:0 12px 28px rgba(0,0,0,0.45);">
            <div style="background:linear-gradient(120deg,#075985 0%,#0284c7 65%,#0369a1 100%);padding:12px 18px;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
                <div style="display:flex;align-items:center;gap:14px;flex-wrap:wrap;">
                    {_html_logo_via("oscuro")}
                    <div style="border-left:1px solid rgba(255,255,255,0.28);padding-left:14px;">
                        <div style="font-size:22px;font-weight:900;line-height:1.1;">{est_sel.upper()}</div>
                        <div style="font-size:11px;opacity:0.9;">{esc_sel} · {franja_sel}</div>
                    </div>
                </div>
                <div style="text-align:right;">
                    <div id="{uid}_reloj" style="font-size:20px;font-weight:900;">🕒 {hora_mostrada}</div>
                    <div style="font-size:10px;font-weight:700;opacity:0.92;">{etiqueta_reloj}</div>
                </div>
            </div>

            <div style="padding:14px 18px;display:flex;flex-direction:column;gap:12px;">
                <div class="{clase_alerta.strip()}" style="background:{alerta_bg};border:1px solid {alerta_br};color:{alerta_fg};padding:10px 13px;border-radius:10px;font-size:12.5px;">
                    {alerta_txt}
                </div>
                {aviso_demora_anden_html}

                <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
                    <div style="background:#111827;border:1px solid #1e293b;border-radius:12px;padding:12px 14px;">
                        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                            <span style="font-size:13px;font-weight:800;color:#38bdf8;">→ Cuatro Caminos</span>
                            <span class="{clase_b1.strip()}" style="background:{b1_bg};color:{b1_fg};padding:2px 8px;border-radius:999px;font-size:10px;font-weight:800;">{b1_txt} · {sat_norte:.0f}%</span>
                        </div>
                        <div style="display:flex;justify-content:space-between;align-items:baseline;">
                            <span style="font-size:22px;font-weight:900;color:{col_t};">{t1_n}</span>
                            <span style="font-size:12px;color:#cbd5e1;">Llega ~<b>{h1_n}</b></span>
                        </div>
                        <div style="font-size:11px;color:#94a3b8;margin-top:4px;">Siguiente: <b>{t2_n}</b> (~{h2_n})</div>
                        <div style="margin-top:8px;">
                            <div style="display:flex;justify-content:space-between;font-size:10px;color:#94a3b8;margin-bottom:3px;">
                                <span>{etiqueta_proxi}</span>
                                <span>{proximidad_pct}%</span>
                            </div>
                            <div style="height:5px;background:#1e293b;border-radius:999px;overflow:hidden;">
                                <div style="width:{proximidad_pct}%;height:100%;background:{col_t};border-radius:999px;"></div>
                            </div>
                        </div>
                    </div>

                    <div style="background:#111827;border:1px solid #1e293b;border-radius:12px;padding:12px 14px;">
                        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                            <span style="font-size:13px;font-weight:800;color:#38bdf8;">→ Tasqueña</span>
                            <span class="{clase_b2.strip()}" style="background:{b2_bg};color:{b2_fg};padding:2px 8px;border-radius:999px;font-size:10px;font-weight:800;">{b2_txt} · {sat_sur:.0f}%</span>
                        </div>
                        <div style="display:flex;justify-content:space-between;align-items:baseline;">
                            <span style="font-size:22px;font-weight:900;color:{col_t};">{t1_s}</span>
                            <span style="font-size:12px;color:#cbd5e1;">Llega ~<b>{h1_s}</b></span>
                        </div>
                        <div style="font-size:11px;color:#94a3b8;margin-top:4px;">Siguiente: <b>{t2_s}</b> (~{h2_s})</div>
                        <div style="margin-top:8px;">
                            <div style="display:flex;justify-content:space-between;font-size:10px;color:#94a3b8;margin-bottom:3px;">
                                <span>{etiqueta_proxi}</span>
                                <span>{proximidad_pct}%</span>
                            </div>
                            <div style="height:5px;background:#1e293b;border-radius:999px;overflow:hidden;">
                                <div style="width:{proximidad_pct}%;height:100%;background:{col_t};border-radius:999px;"></div>
                            </div>
                        </div>
                    </div>
                </div>

                <div style="background:#111827;border:1px solid #1e293b;border-radius:12px;padding:12px 14px;">
                    <div style="display:flex;justify-content:space-between;font-size:11px;color:#94a3b8;margin-bottom:6px;">
                        <span style="font-weight:700;">FORMACIÓN DEL TREN (V1 FRENTE → V9 COLA){" · <span style='color:#fca5a5;'>Vagones ≥100% parpadeando</span>" if hay_vagones_llenos else ""}</span>
                        <span>Mejor: <b>V{vagon_recom}</b> · Más lleno: <b>V{vagon_lleno}</b></span>
                    </div>
                    <div style="background:#0b1120;border:1px solid #1e293b;border-radius:10px;padding:8px 6px 4px 6px;margin-bottom:10px;">
                        {tren_svg}
                    </div>
                    <div style="font-size:12px;color:#e2e8f0;background:#0f172a;border-left:3px solid #38bdf8;padding:7px 10px;border-radius:6px;">
                        <b>Repliegue:</b> {"Sal del andén o busca salida/alterna en " + est_sel + "." if cfg["freno_cero"] else ("Evita <b>V" + str(vagon_lleno) + "</b> (" + f"{sat_vagones[idx_lleno]:.0f}" + "%) y muévete a vagones " + zona_txt + "." if sat_norte >= 85.0 else "Vagones " + zona_txt + " con mayor espacio.")}
                    </div>
                </div>

                <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;background:#111827;border:1px solid #1e293b;border-radius:12px;padding:10px 14px;">
                    <span style="font-size:11px;color:#94a3b8;font-weight:700;">Alternativas / Conexiones:</span>
                    <div style="display:flex;gap:6px;flex-wrap:wrap;">{chips_alt}</div>
                </div>
            </div>
        </div>
        """)

    with tab_conv:
        n_est = len(df_s)
        n_norte = (convoys + 1) // 2
        duracion_vuelta = max(tiempo_total_min, 15.0)
        inicio_op_dt = base_dt.replace(hour=hora_ini_h, minute=0, second=0, microsecond=0)
        min_transcurridos = max(0.0, (base_dt - inicio_op_dt).total_seconds() / 60.0)
        escala_tiempo = 0.0 if cfg["freno_cero"] else (0.55 if cfg["red_vel"] > 0 else 1.0)
        min_efectivos = min_transcurridos * escala_tiempo

        lista_items = []
        for idx_c in range(convoys):
            es_norte = idx_c < n_norte
            origen_term = "Tasqueña" if es_norte else "Cuatro Caminos"
            terminal = "Cuatro Caminos" if es_norte else "Tasqueña"
            k_rel = idx_c if es_norte else (idx_c - n_norte)

            min_salida_rel = k_rel * intervalo_min
            dt_salida = inicio_op_dt + timedelta(minutes=min_salida_rel)
            dt_llegada_term = dt_salida + timedelta(minutes=duracion_vuelta)

            if min_efectivos < min_salida_rel:
                pos_norm = 0.0
                mins_faltan_salida = max(0.0, min_salida_rel - min_efectivos)
                en_espera_salida = True
                en_terminal = False
                mins_a_terminal = mins_faltan_salida + duracion_vuelta
            else:
                en_espera_salida = False
                avance_min = min_efectivos - min_salida_rel
                ciclo_vuelta = avance_min % (duracion_vuelta + intervalo_min)
                if ciclo_vuelta <= duracion_vuelta:
                    pos_norm = float(np.clip(ciclo_vuelta / max(duracion_vuelta, 0.1), 0.0, 1.0))
                    mins_a_terminal = max(0.0, duracion_vuelta - ciclo_vuelta)
                    en_terminal = False
                else:
                    pos_norm = 1.0
                    mins_a_terminal = 0.0
                    en_terminal = True

            pos_pct = round(pos_norm * 100.0, 1)
            idx_e = int(np.clip(round((pos_norm * (n_est - 1)) if es_norte else ((1.0 - pos_norm) * (n_est - 1))), 0, n_est - 1))
            est_cercana = str(df_s.loc[idx_e, "estacion"])
            sat_est_e = float(df_s.loc[idx_e, "saturacion_pct"])
            sat_c = float(np.clip(sat_est_e if es_norte else (sat_est_e * FACTOR_SENTIDO_OPUESTO), 10.0, 130.0))

            hora_salida_str = dt_salida.strftime("%H:%M")
            hora_llegada_str = dt_llegada_term.strftime("%H:%M")

            if cfg["freno_cero"]:
                estado_txt = f"🚨 Detenido (~{cfg['restablecer_min']}m)"
                hora_txt = "Avance detenido"
            elif en_espera_salida:
                estado_txt = f"⏳ En {origen_term}"
                hora_txt = f"Sale <b>{hora_salida_str}</b>"
            elif en_terminal:
                estado_txt = f"🛑 Llegó a {terminal}"
                hora_txt = f"Term. <b>{hora_llegada_str}</b>"
            elif es_altercado:
                estado_txt = "⚠️ Demora por altercado"
                hora_txt = f"Term. ~<b>{(base_dt + timedelta(minutes=mins_a_terminal)).strftime('%H:%M')}</b>"
            elif "lluvia" in esc_sel.lower():
                estado_txt = f"🌧️ Lluvia · {vel_ef:.0f} km/h"
                hora_txt = f"Term. ~<b>{(base_dt + timedelta(minutes=mins_a_terminal)).strftime('%H:%M')}</b>"
            elif cfg["red_vel"] > 0:
                estado_txt = f"⏱️ {esc_sel}"
                hora_txt = f"Term. ~<b>{(base_dt + timedelta(minutes=mins_a_terminal)).strftime('%H:%M')}</b>"
            else:
                estado_txt = f"✅ En ruta · {vel_ef:.0f} km/h"
                hora_txt = f"Term. ~<b>{(base_dt + timedelta(minutes=mins_a_terminal)).strftime('%H:%M')}</b>"

            lista_items.append({
                "num_c": idx_c + 1,
                "origen_term": origen_term,
                "terminal": terminal,
                "est_cercana": est_cercana,
                "pos_pct": pos_pct,
                "sat_pct": sat_c,
                "mins_a_terminal": 9999.0 if cfg["freno_cero"] else mins_a_terminal,
                "estado_txt": estado_txt,
                "hora_txt": hora_txt,
                "hora_salida_str": hora_salida_str,
                "hora_llegada_str": hora_llegada_str,
                "detalle_intervalo": f"Cada ~{intervalo_min:.1f} min (+{min_salida_rel:.1f}m)",
            })

        if modo_orden == "Próxima a terminal":
            lista_items.sort(key=lambda x: (x["mins_a_terminal"], x["num_c"]))
        else:
            lista_items.sort(key=lambda x: x["num_c"])

        filas_conv_html = [_fila_convoy_ordenada_html(it, cfg) for it in lista_items]

        _md(f"""
        {estilos_anim}
        <div style="font-family:'Segoe UI',Arial,sans-serif;width:100%;max-width:880px;box-sizing:border-box;background:#090e1a;color:#f8fafc;border-radius:16px;border:1px solid #1e293b;overflow:hidden;box-shadow:0 12px 28px rgba(0,0,0,0.45);">
            <div style="background:linear-gradient(120deg,#0f172a 0%,#1e3a8a 65%,#0369a1 100%);padding:12px 18px;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
                {_html_logo_via("oscuro")}
                <div style="text-align:right;">
                    <div style="font-size:15px;font-weight:900;color:#38bdf8;">CONVOYS · {convoys} ACTIVOS (INICIO {hora_ini_h:02d}:00)</div>
                    <div style="font-size:11px;color:#e2e8f0;">Intervalo ~{intervalo_min:.1f} min · Trayecto ~{duracion_vuelta:.0f} min · {hora_mostrada}</div>
                </div>
            </div>
            <div style="padding:14px 18px;display:flex;flex-direction:column;gap:8px;max-height:430px;overflow-y:auto;">
                {"".join(filas_conv_html)}
            </div>
        </div>
        """)

    with tab_int:
        n_est = len(df_s)
        es_hacia_norte = "Cuatro Caminos" in sentido_int
        terminal_int = "Cuatro Caminos" if es_hacia_norte else "Tasqueña"
        if es_hacia_norte:
            idx_sig = min(n_est - 1, idx_est + 1)
            avance_linea_pct = round((idx_est / max(n_est - 1, 1)) * 100.0, 1)
        else:
            idx_sig = max(0, idx_est - 1)
            avance_linea_pct = round(((n_est - 1 - idx_est) / max(n_est - 1, 1)) * 100.0, 1)

        est_sig = str(df_s.loc[idx_sig, "estacion"])
        dist_sig = float(df_s.loc[idx_sig, "distancia_tramo_km"]) if idx_est != idx_sig else 0.60
        mins_sig = 0.0 if cfg["freno_cero"] else round(((dist_sig / max(vel_ef, 0.5)) * 60.0) + (cfg["extra_tramo_min"] if cfg["red_vel"] > 0 else 0.0), 1)
        eta_sig_str = "DETENIDO" if cfg["freno_cero"] else f"~{mins_sig} min ({_hora_llegada(base_dt, mins_sig)})"

        _md(f"""
        {estilos_anim}
        <div style="font-family:'Segoe UI',Arial,sans-serif;width:100%;max-width:880px;box-sizing:border-box;background:#090e1a;color:#f8fafc;border-radius:16px;border:1px solid #1e293b;overflow:hidden;box-shadow:0 12px 28px rgba(0,0,0,0.45);">
            <div style="background:linear-gradient(120deg,#064e3b 0%,#0f766e 65%,#0369a1 100%);padding:12px 18px;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
                {_html_logo_via("oscuro")}
                <div style="text-align:right;">
                    <div style="font-size:15px;font-weight:900;color:#a7f3d0;">INTERIOR DEL CONVOY · {sentido_int.upper()}</div>
                    <div style="font-size:11px;color:#e2e8f0;">Estación actual: <b>{est_sel}</b> · Próxima: <b>{est_sig}</b> ({eta_sig_str})</div>
                </div>
            </div>
            <div style="padding:14px 18px;display:flex;flex-direction:column;gap:12px;">
                {aviso_demora_anden_html}
                <div style="background:#111827;border:1px solid #1e293b;border-radius:12px;padding:12px 14px;">
                    <div style="display:flex;justify-content:space-between;font-size:11px;color:#94a3b8;margin-bottom:6px;">
                        <span style="font-weight:700;">OCUPACIÓN POR VAGÓN (V1 → V9) · Avance hacia {terminal_int}: <b>{avance_linea_pct:.0f}%</b></span>
                        <span>Menos cargado: <b>V{vagon_recom}</b> · Más cargado: <b>V{vagon_lleno}</b></span>
                    </div>
                    <div style="background:#0b1120;border:1px solid #1e293b;border-radius:10px;padding:8px 6px 4px 6px;margin-bottom:10px;">
                        {tren_svg}
                    </div>
                    <div style="font-size:12px;color:#e2e8f0;background:#0f172a;border-left:3px solid #2dd4bf;padding:7px 10px;border-radius:6px;">
                        {repliegue_corto}
                    </div>
                </div>
                <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;background:#111827;border:1px solid #1e293b;border-radius:12px;padding:10px 14px;">
                    <span style="font-size:11px;color:#94a3b8;font-weight:700;">Correspondencia / Salidas en {est_sel}:</span>
                    <div style="display:flex;gap:6px;flex-wrap:wrap;">{chips_alt}</div>
                </div>
            </div>
        </div>
        """)

    with tab_back:
        sat_arr = df_s["saturacion_pct"].to_numpy(dtype=float)
        dist_arr = df_s["distancia_acum_km"].to_numpy(dtype=float)
        pres_arr = df_s["presion_bar"].to_numpy(dtype=float)

        media_sat = float(np.mean(sat_arr))
        mediana_sat = float(np.median(sat_arr))
        std_sat = float(np.std(sat_arr))
        max_sat = float(np.max(sat_arr))

        n_comodas = int(np.sum(sat_arr < UMBRAL_COMODO))
        n_concurridas = int(np.sum((sat_arr >= UMBRAL_COMODO) & (sat_arr < UMBRAL_SATURADO)))
        n_saturadas = int(np.sum(sat_arr >= UMBRAL_SATURADO))

        pend_km, inter_km = np.polyfit(dist_arr, sat_arr, 1)
        y_pred_km = pend_km * dist_arr + inter_km
        r2_km = (1.0 - float(np.sum((sat_arr - y_pred_km) ** 2)) / float(np.sum((sat_arr - media_sat) ** 2))) if float(np.sum((sat_arr - media_sat) ** 2)) > 0 else 0.0

        pend_pr, inter_pr = np.polyfit(sat_arr, pres_arr, 1)
        y_pred_pr = pend_pr * sat_arr + inter_pr
        r2_pr = (1.0 - float(np.sum((pres_arr - y_pred_pr) ** 2)) / float(np.sum((pres_arr - float(np.mean(pres_arr))) ** 2))) if float(np.sum((pres_arr - float(np.mean(pres_arr))) ** 2)) > 0 else 0.0

        frec_h = (60.0 / intervalo_min) if intervalo_min > 0 else 0.0
        p_2026 = float(sim["suma_base"])
        p_2027 = float(sim["proy_2027"])
        p_2028 = float(sim["proy_2028"])
        p_2029 = float(sim["proy_2029"])
        anios_proy = ["2026", "2027", "2028", "2029"]
        vals_proy = [p_2026, p_2027, p_2028, p_2029]

        _md(f"""
        {estilos_anim}
        <div style="font-family:'Segoe UI',Arial,sans-serif;width:100%;max-width:880px;box-sizing:border-box;background:#090e1a;color:#f8fafc;border-radius:16px;border:1px solid #1e293b;overflow:hidden;box-shadow:0 12px 28px rgba(0,0,0,0.45);">
            <div style="background:linear-gradient(120deg,#1e1b4b 0%,#3730a3 65%,#0369a1 100%);padding:12px 18px;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
                {_html_logo_via("oscuro")}
                <div style="text-align:right;">
                    <div style="font-size:15px;font-weight:900;color:#c7d2fe;">BACKEND · ESTADÍSTICOS LÍNEA 2</div>
                    <div style="font-size:11px;color:#e2e8f0;">{esc_sel} · Foco: <b>{est_sel}</b> · {hora_mostrada}</div>
                </div>
            </div>

            <div style="padding:14px 18px;display:flex;flex-direction:column;gap:10px;">
                <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:10px;">
                    <div style="background:#111827;border:1px solid #1e293b;border-radius:10px;padding:9px 12px;">
                        <div style="font-size:10px;color:#94a3b8;font-weight:700;text-transform:uppercase;">Sat. media / mediana</div>
                        <div style="font-size:17px;font-weight:900;color:#38bdf8;margin-top:2px;">{media_sat:.1f}% <span style="font-size:11px;color:#cbd5e1;font-weight:600;">/ {mediana_sat:.1f}%</span></div>
                        <div style="font-size:10px;color:#94a3b8;margin-top:2px;">Desv. est.: <b>{std_sat:.1f}%</b> · {len(df_s)} est.</div>
                    </div>
                    <div style="background:#111827;border:1px solid #1e293b;border-radius:10px;padding:9px 12px;">
                        <div style="font-size:10px;color:#94a3b8;font-weight:700;text-transform:uppercase;">Estación crítica</div>
                        <div style="font-size:14px;font-weight:900;color:#fca5a5;margin-top:3px;">{sim['est_critica']} <span style="font-size:11px;">({max_sat:.1f}%)</span></div>
                        <div style="font-size:10px;color:#94a3b8;margin-top:2px;">Presión máx.: <b>{sim['pres_max']:.2f} bar</b></div>
                    </div>
                    <div style="background:#111827;border:1px solid #1e293b;border-radius:10px;padding:9px 12px;">
                        <div style="font-size:10px;color:#94a3b8;font-weight:700;text-transform:uppercase;">Regresión (Sat vs km)</div>
                        <div style="font-size:15px;font-weight:900;color:#a5b4fc;margin-top:2px;">{pend_km:+.1f} %/km</div>
                        <div style="font-size:10px;color:#94a3b8;margin-top:2px;">Ajuste R² = <b>{r2_km:.2f}</b> · Sat→Pres R²=<b>{r2_pr:.2f}</b></div>
                    </div>
                    <div style="background:#111827;border:1px solid #1e293b;border-radius:10px;padding:9px 12px;">
                        <div style="font-size:10px;color:#94a3b8;font-weight:700;text-transform:uppercase;">Proyección 2029</div>
                        <div style="font-size:17px;font-weight:900;color:#4ade80;margin-top:2px;">{p_2029:,.0f}</div>
                        <div style="font-size:10px;color:#94a3b8;margin-top:2px;">Crec. {tasa_pct:.1f}%/año · K={k_susp:.1f}</div>
                    </div>
                </div>

                <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:10px;">
                    <div style="background:#111827;border:1px solid #1e293b;border-radius:10px;padding:8px 12px;">
                        <div style="font-size:10px;color:#94a3b8;font-weight:700;text-transform:uppercase;">Intervalo / Frecuencia</div>
                        <div style="font-size:14px;font-weight:900;color:#e2e8f0;margin-top:2px;">{"DETENIDO" if cfg["freno_cero"] else f"~{intervalo_min:.1f} min · {frec_h:.1f}/h"}</div>
                        <div style="font-size:10px;color:#94a3b8;margin-top:2px;">Convoys activos: <b>{convoys}</b></div>
                    </div>
                    <div style="background:#111827;border:1px solid #1e293b;border-radius:10px;padding:8px 12px;">
                        <div style="font-size:10px;color:#94a3b8;font-weight:700;text-transform:uppercase;">Recorrido / Vel. ef.</div>
                        <div style="font-size:14px;font-weight:900;color:#e2e8f0;margin-top:2px;">{tiempo_total_min:.1f} min · {vel_ef:.1f} km/h</div>
                        <div style="font-size:10px;color:#94a3b8;margin-top:2px;">Long. acum.: <b>{dist_arr[-1]:.2f} km</b></div>
                    </div>
                    <div style="background:#111827;border:1px solid #1e293b;border-radius:10px;padding:8px 12px;">
                        <div style="font-size:10px;color:#94a3b8;font-weight:700;text-transform:uppercase;">Suspensión ({est_sel[:12]})</div>
                        <div style="font-size:14px;font-weight:900;color:#fbbf24;margin-top:2px;">{presion_est:.2f} bar <span style="font-size:11px;color:#cbd5e1;">(K={k_susp:.1f})</span></div>
                        <div style="font-size:10px;color:#94a3b8;margin-top:2px;">Sat. estación: <b>{sat_norte:.1f}%</b></div>
                    </div>
                    <div style="background:#111827;border:1px solid #1e293b;border-radius:10px;padding:8px 12px;">
                        <div style="font-size:10px;color:#94a3b8;font-weight:700;text-transform:uppercase;">Demanda / Sentido</div>
                        <div style="font-size:14px;font-weight:900;color:#c4b5fd;margin-top:2px;">Pico {pico_pct:.0f}% · SC {sent_crit:.2f}</div>
                        <div style="font-size:10px;color:#94a3b8;margin-top:2px;">Telemetría: <b>BLE / Neumática</b></div>
                    </div>
                </div>

                <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;background:#111827;border:1px solid #1e293b;border-radius:12px;padding:9px 14px;font-size:11px;color:#cbd5e1;">
                    <div>
                        <div style="font-weight:700;color:#94a3b8;font-size:10px;text-transform:uppercase;">Clasificación (&lt;{UMBRAL_COMODO:.0f}% / ≥{UMBRAL_SATURADO:.0f}%)</div>
                        <div style="margin-top:3px;">🟢 Cómodas: <b>{n_comodas}</b> · 🟡 Concurridas: <b>{n_concurridas}</b> · 🔴 Saturadas: <b>{n_saturadas}</b></div>
                    </div>
                    <div style="border-left:1px solid #1e293b;padding-left:12px;">
                        <div style="font-weight:700;color:#94a3b8;font-size:10px;text-transform:uppercase;">Afluencia anual ({tasa_pct:.1f}%/año)</div>
                        <div style="margin-top:3px;color:#e2e8f0;">2026: <b>{p_2026:,.0f}</b> · 2027: <b>{p_2027:,.0f}</b> · 2028: <b>{p_2028:,.0f}</b> · 2029: <b style="color:#4ade80;">{p_2029:,.0f}</b></div>
                    </div>
                </div>
            </div>
        </div>
        """)

        fig1, axes1 = plt.subplots(1, 3, figsize=(10.5, 2.95), facecolor="#090e1a")
        for ax in axes1:
            ax.set_facecolor("#111827")
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.spines["left"].set_color("#334155")
            ax.spines["bottom"].set_color("#334155")
            ax.tick_params(colors="#cbd5e1", labelsize=7.5)

        sizes_pie = [n_comodas, n_concurridas, n_saturadas]
        labels_pie = ["Cómoda", "Concurrida", "Saturada"]
        colors_pie = ["#22c55e", "#f59e0b", "#ef4444"]
        if sum(sizes_pie) > 0:
            _, _, autotexts = axes1[0].pie(
                sizes_pie, labels=labels_pie, colors=colors_pie, autopct="%1.0f%%",
                startangle=140, pctdistance=0.72,
                wedgeprops=dict(width=0.45, edgecolor="#090e1a", linewidth=1.4),
                textprops=dict(color="#e2e8f0", fontsize=7.2, fontweight="bold"),
            )
            for at in autotexts:
                at.set_color("#ffffff")
                at.set_fontsize(7.0)
                at.set_fontweight("bold")
        axes1[0].set_title("1. Proporción por saturación", fontsize=8.8, fontweight="bold", color="#f8fafc", loc="left", pad=6)

        bins_h = np.linspace(max(0.0, float(np.min(sat_arr)) - 5.0), max(105.0, float(np.max(sat_arr)) + 5.0), 7)
        axes1[1].hist(sat_arr, bins=bins_h, color="#38bdf8", edgecolor="#090e1a", alpha=0.92)
        axes1[1].axvline(media_sat, color="#4ade80", linestyle="--", linewidth=1.2, label=f"Media {media_sat:.0f}%")
        axes1[1].axvline(UMBRAL_SATURADO, color="#f87171", linestyle=":", linewidth=1.2, label=f"{UMBRAL_SATURADO:.0f}%")
        axes1[1].grid(axis="y", linestyle="--", alpha=0.25, color="#64748b")
        axes1[1].set_title("2. Histograma de saturación", fontsize=8.8, fontweight="bold", color="#f8fafc", loc="left", pad=6)
        axes1[1].set_xlabel("Saturación (%)", fontsize=7.5, color="#94a3b8")
        axes1[1].set_ylabel("Estaciones", fontsize=7.5, color="#94a3b8")
        axes1[1].legend(frameon=False, fontsize=6.8, loc="upper right", labelcolor="#e2e8f0")

        axes1[2].scatter(dist_arr, sat_arr, color="#38bdf8", s=22, alpha=0.9, label="Estaciones")
        axes1[2].scatter([dist_arr[idx_est]], [sat_norte], color="#f87171", s=48, zorder=5, label=f"{est_sel[:10]}")
        x_linea_km = np.linspace(float(np.min(dist_arr)), float(np.max(dist_arr)), 50)
        axes1[2].plot(x_linea_km, pend_km * x_linea_km + inter_km, color="#fbbf24", linewidth=1.6, label=f"R²={r2_km:.2f}")
        axes1[2].grid(True, linestyle="--", alpha=0.25, color="#64748b")
        axes1[2].set_title("3. Regresión: distancia vs sat.", fontsize=8.8, fontweight="bold", color="#f8fafc", loc="left", pad=6)
        axes1[2].set_xlabel("Distancia acumulada (km)", fontsize=7.5, color="#94a3b8")
        axes1[2].set_ylabel("Saturación (%)", fontsize=7.5, color="#94a3b8")
        axes1[2].legend(frameon=False, fontsize=6.8, loc="lower right", labelcolor="#e2e8f0")

        plt.tight_layout(pad=0.8)
        st.pyplot(fig1)
        plt.close(fig1)

        _md(f"""
        <div style="font-family:'Segoe UI',Arial,sans-serif;width:100%;max-width:880px;box-sizing:border-box;background:#111827;border:1px solid #1e293b;border-radius:10px;padding:8px 12px;margin:4px 0 10px 0;font-size:11px;color:#cbd5e1;line-height:1.4;">
            <b>Lectura fila 1:</b> (1) Muestra cuántas de las {len(df_s)} estaciones caen en cada nivel según tus cortes. (2) Agrupa las estaciones por rango de saturación y marca la media ({media_sat:.1f}%). (3) Muestra cómo cambia la saturación a lo largo de los kilómetros de la línea ({pend_km:+.1f} %/km, R²={r2_km:.2f}).
        </div>
        """)

        fig2, axes2 = plt.subplots(1, 3, figsize=(10.5, 2.9), facecolor="#090e1a")
        for ax in axes2:
            ax.set_facecolor("#111827")
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.spines["left"].set_color("#334155")
            ax.spines["bottom"].set_color("#334155")
            ax.tick_params(colors="#cbd5e1", labelsize=7.5)

        axes2[0].scatter(sat_arr, pres_arr, color="#fbbf24", s=22, alpha=0.9, label="Estaciones")
        axes2[0].scatter([sat_norte], [presion_est], color="#38bdf8", s=48, zorder=5, label=f"{est_sel[:10]}")
        x_sat_grid = np.linspace(float(np.min(sat_arr)), float(np.max(sat_arr)), 50)
        axes2[0].plot(x_sat_grid, pend_pr * x_sat_grid + inter_pr, color="#a5b4fc", linewidth=1.6, label=f"R²={r2_pr:.2f}")
        axes2[0].grid(True, linestyle="--", alpha=0.25, color="#64748b")
        axes2[0].set_title("4. Relación: sat. vs presión", fontsize=8.8, fontweight="bold", color="#f8fafc", loc="left", pad=6)
        axes2[0].set_xlabel("Saturación (%)", fontsize=7.5, color="#94a3b8")
        axes2[0].set_ylabel("Presión (bar)", fontsize=7.5, color="#94a3b8")
        axes2[0].legend(frameon=False, fontsize=6.8, loc="lower right", labelcolor="#e2e8f0")

        bins_p = np.linspace(max(0.0, float(np.min(pres_arr)) - 0.5), float(np.max(pres_arr)) + 0.5, 7)
        conteos_p, _, _ = axes2[1].hist(pres_arr, bins=bins_p, color="#a78bfa", edgecolor="#090e1a", alpha=0.92)
        media_p = float(np.mean(pres_arr))
        axes2[1].axvline(media_p, color="#fbbf24", linestyle="--", linewidth=1.2, label=f"Med. {media_p:.1f}")
        axes2[1].set_ylim(0, max(float(np.max(conteos_p)) * 1.28, 2.0))
        axes2[1].grid(axis="y", linestyle="--", alpha=0.25, color="#64748b")
        axes2[1].set_title("5. Histograma de presión (bar)", fontsize=8.8, fontweight="bold", color="#f8fafc", loc="left", pad=6)
        axes2[1].set_xlabel("Presión neumática (bar)", fontsize=7.5, color="#94a3b8")
        axes2[1].set_ylabel("Estaciones", fontsize=7.5, color="#94a3b8")
        axes2[1].legend(frameon=False, fontsize=6.8, loc="upper right", labelcolor="#e2e8f0")

        colores_barras = ["#38bdf8", "#60a5fa", "#818cf8", "#4ade80"]
        barras_p = axes2[2].bar(anios_proy, vals_proy, color=colores_barras, width=0.50, edgecolor="#090e1a")
        for b_rect, v_val in zip(barras_p, vals_proy):
            axes2[2].text(
                b_rect.get_x() + b_rect.get_width() / 2.0,
                v_val,
                f"{v_val/1000:.0f}k",
                ha="center", va="bottom", fontsize=7.2, fontweight="bold", color="#f8fafc"
            )
        axes2[2].grid(axis="y", linestyle="--", alpha=0.25, color="#64748b")
        axes2[2].set_title(f"6. Proyección ({tasa_pct:.1f}%/año)", fontsize=8.8, fontweight="bold", color="#f8fafc", loc="left", pad=6)
        axes2[2].set_xlabel("Año", fontsize=7.5, color="#94a3b8")
        axes2[2].set_ylabel("Afluencia", fontsize=7.5, color="#94a3b8")
        axes2[2].set_ylim(0, max(vals_proy) * 1.20 if max(vals_proy) > 0 else 1.0)

        plt.tight_layout(pad=0.8)
        st.pyplot(fig2)
        plt.close(fig2)

        _md(f"""
        <div style="font-family:'Segoe UI',Arial,sans-serif;width:100%;max-width:880px;box-sizing:border-box;background:#111827;border:1px solid #1e293b;border-radius:10px;padding:8px 12px;margin-top:4px;font-size:11px;color:#cbd5e1;line-height:1.4;">
            <b>Lectura fila 2:</b> (4) Cruza ocupación con presión neumática (bar) para ver cómo responde la suspensión (R²={r2_pr:.2f}). (5) Distribuye las presiones en bar entre estaciones con tu constante K={k_susp:.1f}. (6) Muestra el crecimiento anual estimado de afluencia de 2026 a 2029 con tu tasa del {tasa_pct:.1f}% anual.
        </div>
        """)

        with st.expander("📋 Tabla completa de la simulación (24 estaciones)"):
            st.dataframe(df_s, hide_index=True)

    # ---- Reloj y sonido (JS en componente HTML; Streamlit no ejecuta <script> dentro de markdown) ----
    components.html(_js_reloj_audio(js_mode, js_audio_flags, uid), height=0)


def _js_reloj_audio(js_mode, js_audio_flags, uid):
    """Reloj en vivo del encabezado del andén y tonos de alerta (mismos tonos que el original)."""
    return """
<script>
(function() {
    var W = window;
    try { var _t = window.parent.document; W = window.parent; } catch (e) { W = window; }
    var mode = [__JS_MODE__];
    var startMs = Date.now();
    function pad(n) { return String(n).padStart(2, "0"); }
    function tick() {
        var el = null;
        try { el = W.document.getElementById("__UID___reloj"); } catch (e) {}
        if (!el) return;
        var hh, mm, ss;
        if (mode[0] === 'pico' || mode[0] === 'manual') {
            var elapsedSec = mode[3] + Math.floor((Date.now() - startMs) / 1000);
            var baseSec = mode[1] * 3600 + mode[2] * 60 + elapsedSec;
            hh = pad(Math.floor((baseSec % 86400) / 3600));
            mm = pad(Math.floor((baseSec % 3600) / 60));
            ss = pad(baseSec % 60);
        } else {
            var now = new Date();
            var cdmx = new Date(now.toLocaleString("en-US", { timeZone: "America/Mexico_City" }));
            hh = pad(cdmx.getHours()); mm = pad(cdmx.getMinutes()); ss = pad(cdmx.getSeconds());
        }
        el.textContent = "\\uD83D\\uDD52 " + hh + ":" + mm + ":" + ss;
    }
    setInterval(tick, 1000);

    function _viaCtx() {
        var Ctx = W.AudioContext || W.webkitAudioContext || window.AudioContext || window.webkitAudioContext;
        if (!Ctx) return null;
        if (!W._viaAudioCtx) W._viaAudioCtx = new Ctx();
        if (W._viaAudioCtx.state === "suspended") { W._viaAudioCtx.resume().catch(function(){}); }
        return W._viaAudioCtx;
    }
    function _pulsoAlerta(ctx, freq, inicio, duracion, picoVol, tipo) {
        var osc = ctx.createOscillator();
        var gain = ctx.createGain();
        osc.type = tipo || "triangle";
        osc.frequency.setValueAtTime(freq, inicio);
        gain.gain.setValueAtTime(0.0001, inicio);
        gain.gain.linearRampToValueAtTime(picoVol, inicio + 0.02);
        gain.gain.setValueAtTime(picoVol * 0.85, inicio + duracion * 0.65);
        gain.gain.exponentialRampToValueAtTime(0.0001, inicio + duracion);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(inicio);
        osc.stop(inicio + duracion + 0.03);
    }
    function _sonarLlegadaTren() {
        var ctx = _viaCtx(); if (!ctx) return;
        var t = ctx.currentTime + 0.02;
        _pulsoAlerta(ctx, 698.46, t, 0.20, 0.14, "sine");
        _pulsoAlerta(ctx, 880.00, t + 0.15, 0.30, 0.15, "triangle");
    }
    function _sonarAvisoEscenario(critico) {
        var ctx = _viaCtx(); if (!ctx) return;
        var t = ctx.currentTime + 0.04;
        var f1 = critico ? 523.25 : 587.33;
        var f2 = critico ? 392.00 : 440.00;
        _pulsoAlerta(ctx, f1, t, 0.20, 0.20, "triangle");
        _pulsoAlerta(ctx, f2, t + 0.22, 0.22, 0.20, "triangle");
        _pulsoAlerta(ctx, f1, t + 0.50, 0.20, 0.21, "triangle");
        _pulsoAlerta(ctx, f2, t + 0.72, 0.28, 0.20, "triangle");
    }
    var flags = __JS_FLAGS__;
    if (flags.on) {
        if (flags.esc) _sonarAvisoEscenario(flags.crit);
        else if (flags.proxi) _sonarLlegadaTren();
    }
})();
</script>
""".replace("__JS_MODE__", js_mode).replace("__JS_FLAGS__", js_audio_flags).replace("__UID__", uid)



# ===================== INTERFAZ (controles nativos de Streamlit) =====================
_estilos_pagina = """
<style>
@keyframes viaPulsoLleno {
    0%, 100% { opacity: 1; filter: drop-shadow(0 0 0px rgba(239,68,68,0)); }
    50% { opacity: 0.42; filter: drop-shadow(0 0 7px rgba(248,113,113,0.85)); }
}
@keyframes viaAlertaSuave {
    0%, 100% { transform: translateY(0px); }
    50% { transform: translateY(-1.5px); }
}
.via-vagon-lleno { animation: viaPulsoLleno 1.05s ease-in-out infinite; }
.via-alerta-pulso { animation: viaAlertaSuave 1.6s ease-in-out infinite; }
</style>
"""
_md(_estilos_pagina)

# --- Encabezado con logo ---
_md(f"""
<div style="font-family:'Segoe UI',Arial,sans-serif;background:linear-gradient(120deg,#075985 0%,#0284c7 65%,#0369a1 100%);padding:12px 18px;border-radius:14px;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:8px;">
    {_html_logo_via("oscuro")}
    <div style="text-align:right;color:#ffffff;">
        <div style="font-size:15px;font-weight:900;">Dashboard · Línea 2 Metro CDMX</div>
        <div style="font-size:11px;opacity:0.9;">Simulador paramétrico · Cuatro Caminos ⇄ Tasqueña</div>
    </div>
</div>
""")

if LOGO_VIA_B64 is None:
    with st.expander("🖼️ Logo no encontrado: sube tu imagen (opcional)"):
        st.caption(f"No se encontró '{NOMBRE_LOGO_VIA}' en la raíz del repositorio.")
        _logo_up = st.file_uploader("Logo de V.Í.A", type=["png", "jpg", "jpeg", "webp"], key="logo_uploader")
        if _logo_up is not None:
            try:
                st.session_state["logo_subido_b64"] = _cargar_logo_desde_bytes(_logo_up.getvalue())
            except Exception as _e:
                st.warning(f"⚠️ No se pudo procesar el logo: {_e}")
            else:
                st.rerun()

# --- Controles ---
c1, c2, c3, c4 = st.columns([1, 1.3, 1.3, 0.7])
with c1:
    st.selectbox("Estación:", ESTACIONES_L2, key="est_via", on_change=_on_cambio_estacion)
with c2:
    st.selectbox("Escenario:", list(ESCENARIOS_VIA.keys()), key="esc_via", on_change=_on_cambio_escenario)
with c3:
    st.selectbox("Perfil hora:", OPCIONES_FRANJA, key="franja_via", on_change=_aplicar_franja)
with c4:
    st.write("")
    st.button("🕒 Hora normal", on_click=_volver_hora_normal, use_container_width=True)

c5, c6, c7, c8, c9 = st.columns([0.9, 0.9, 1.2, 1.3, 1.1])
with c5:
    st.write("")
    st.toggle("🔊 Sonido: ON" if st.session_state.get("audio_on", True) else "🔇 Sonido: OFF", key="audio_on")
with c6:
    st.write("")
    st.button("🔔 Probar alerta", on_click=_on_probar_tono, use_container_width=True)
with c7:
    st.slider("Inicio op. (h):", min_value=5, max_value=10, step=1, key="hora_inicio_op")
with c8:
    st.selectbox("Orden:", OPCIONES_ORDEN, key="orden_conv")
with c9:
    st.selectbox("Tu sentido:", OPCIONES_SENTIDO, key="sentido_interior")

_franja_actual = st.session_state["franja_via"]
if _franja_actual in (FRANJA_PICO_AM, FRANJA_PICO_PM):
    fr1, fr2 = st.columns([2, 1])
    with fr1:
        st.slider("Ajuste pico:", min_value=0, max_value=150, step=1, key="offset_pico", on_change=_on_offset_change)
    with fr2:
        st.write("")
        _rango_txt = "07:00 – 09:30" if _franja_actual == FRANJA_PICO_AM else "18:00 – 20:30"
        _md(f'<span style="font-size:11px;color:#38bdf8;font-weight:700;">Rango: {_rango_txt} (0–150 min)</span>')
elif _franja_actual == FRANJA_MANUAL:
    fm1, fm2, _fm3 = st.columns([1, 1, 1])
    with fm1:
        st.slider("Hora aprox:", min_value=5, max_value=23, step=1, key="hora_man")
    with fm2:
        st.slider("Minuto:", min_value=0, max_value=59, step=1, key="min_man")

s1, s2, s3 = st.columns(3)
with s1:
    st.slider("Convoys:", min_value=4, max_value=40, step=1, key="conv_via")
with s2:
    st.slider("Vel. (km/h):", min_value=10.0, max_value=60.0, step=0.5, key="vel_via")
with s3:
    st.slider("Demanda pico %:", min_value=5.0, max_value=45.0, step=1.0, key="pico_via")

# --- Pestañas ---
_tab_user, _tab_conv, _tab_int, _tab_back = st.tabs([
    "Frontend · Andén/Usuario",
    "Convoys en Línea",
    "Interior · Vagón",
    "Backend · Estadísticos",
])

# --- Parámetros avanzados (acordeón) ---
# Los sliders se declaran ANTES de calcular para que sus valores estén vigentes en esta corrida.
with st.expander("Parámetros avanzados (sentido crítico, suspensión y proyección)", expanded=False):
    a1, a2, a3 = st.columns(3)
    with a1:
        st.slider("Sent. crit.:", min_value=0.30, max_value=1.00, step=0.05, key="sent_via")
    with a2:
        st.slider("K susp. (bar):", min_value=2.0, max_value=15.0, step=0.5, key="ksusp_via")
    with a3:
        st.slider("Crec. %/año:", min_value=0.0, max_value=12.0, step=0.5, key="tasa_via")

actualizar_dashboard_via(_tab_user, _tab_conv, _tab_int, _tab_back)
