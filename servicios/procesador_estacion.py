# Análisis de una señal de estación

import numpy as np
from servicios.picker import procesar_senal

SHAPE_ESPERADO = (6000, 3)

# Detección y análisis P/S de la estación


def procesar_estacion(id_estacion, X, inicio_utc, fin_utc):
    if not id_estacion:
        return {
            "status": "error",
            "estacion": id_estacion,
            "motivo": "id_estacion vacio",
        }
    if X is None:
        return {"status": "error", "estacion": id_estacion, "motivo": "senal X es None"}
    if inicio_utc is None:
        return {
            "status": "error",
            "estacion": id_estacion,
            "motivo": "inicio_utc no presente",
        }
    if fin_utc is None:
        return {
            "status": "error",
            "estacion": id_estacion,
            "motivo": "fin_utc no presente",
        }
    X_arr = np.asarray(X, dtype=np.float32)
    if X_arr.shape != SHAPE_ESPERADO:
        return {
            "status": "error",
            "estacion": id_estacion,
            "motivo": f"Shape invalido: {X_arr.shape}. Esperado: {SHAPE_ESPERADO}",
        }
    resultado_picker = procesar_senal(X_arr)
    if resultado_picker.get("status") == "error":
        return {
            "status": "error",
            "estacion": id_estacion,
            "motivo": resultado_picker.get("mensaje", "Picker fallo"),
        }
    picker_valido = resultado_picker.get("picker_valido", False)
    p_segundos = resultado_picker.get("p_segundos")
    s_segundos = resultado_picker.get("s_segundos")
    sp_segundos = resultado_picker.get("sp_segundos")
    prob_p = resultado_picker.get("prob_p")
    prob_s = resultado_picker.get("prob_s")
    tiempo_p_utc = None
    tiempo_s_utc = None
    if picker_valido:
        if p_segundos is not None and inicio_utc is not None:
            tiempo_p_utc = inicio_utc + p_segundos
        if s_segundos is not None and inicio_utc is not None:
            tiempo_s_utc = inicio_utc + s_segundos
    return {
        "status": "ok",
        "estacion": id_estacion,
        "inicio_utc": inicio_utc,
        "fin_utc": fin_utc,
        "picker_valido": picker_valido,
        "motivo": resultado_picker.get("motivo"),
        "p_segundos": p_segundos,
        "s_segundos": s_segundos,
        "sp_segundos": sp_segundos,
        "tiempo_p_utc": tiempo_p_utc,
        "tiempo_s_utc": tiempo_s_utc,
        "prob_p": prob_p,
        "prob_s": prob_s,
    }
