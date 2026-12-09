# Identificación de las llegadas de ondas P y S

import os
import threading
import numpy as np
import tensorflow as tf
from scipy.signal import butter, sosfiltfilt, find_peaks, resample_poly

RUTA_MODELO_PICKER = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "modelos",
    "picker_ps_dilatado_40Hz.keras",
)

FRECUENCIA_ENTRADA = 100.0

FRECUENCIA_MUESTREO = 40.0

SHAPE_MODELO = (2400, 3)

SHAPE_ESPERADO = (6000, 3)

DURACION_VENTANA = SHAPE_ESPERADO[0] / FRECUENCIA_ENTRADA

USAR_HIGHPASS = True

FRECUENCIA_HIGHPASS = 0.5

ORDEN_HIGHPASS = 4

MARGEN_BORDE_SEG = 1.0

UMBRAL_P = 0.5

UMBRAL_S = 0.3

SP_MIN_SEG = 0.5

TOP_PICOS_P = 10

TOP_PICOS_S = 10

DISTANCIA_MIN_PICOS_SEG = 0.5

_modelo_picker = None

_modelo_lock = threading.Lock()

# Carga del modelo P/S


def cargar_modelo_picker():
    global _modelo_picker
    if _modelo_picker is None:
        with _modelo_lock:
            if _modelo_picker is None:
                if not os.path.exists(RUTA_MODELO_PICKER):
                    raise FileNotFoundError(
                        f"No existe el modelo P/S: {RUTA_MODELO_PICKER}"
                    )
                modelo = tf.keras.models.load_model(RUTA_MODELO_PICKER, compile=False)
                if tuple(modelo.input_shape[1:]) != SHAPE_MODELO or tuple(
                    modelo.output_shape[1:]
                ) != (2400, 2):
                    raise ValueError(
                        "El modelo P/S debe recibir (2400, 3) y devolver (2400, 2) a 40 Hz."
                    )
                _modelo_picker = modelo
                print("Picker CNN dilatada de 40 Hz cargado.")
    return _modelo_picker


# Preparación de las señales


def quitar_media_canales(X):
    medias = X.mean(axis=0, keepdims=True)
    return (X - medias).astype(np.float32)


def aplicar_highpass(X):
    if not USAR_HIGHPASS:
        return X.astype(np.float32, copy=True)
    sos = butter(
        ORDEN_HIGHPASS,
        FRECUENCIA_HIGHPASS,
        btype="highpass",
        fs=FRECUENCIA_ENTRADA,
        output="sos",
    )
    salida = np.zeros_like(X, dtype=np.float32)
    for canal in range(3):
        salida[:, canal] = sosfiltfilt(sos, X[:, canal])
    return salida.astype(np.float32)


def preprocesar_senal(X):
    X = np.asarray(X, dtype=np.float32)
    if X.shape != SHAPE_ESPERADO or not np.isfinite(X).all():
        raise ValueError("Se requiere una señal finita (6000, 3) a 100 Hz.")
    X = quitar_media_canales(X)
    X = aplicar_highpass(X)
    X = resample_poly(X, up=2, down=5, axis=0).astype(np.float32)
    if X.shape != SHAPE_MODELO:
        raise ValueError("El remuestreo P/S no produjo (2400, 3).")
    return X


def normalizar_picker(X):
    media = X.mean(axis=(1, 2), keepdims=True)
    desviacion = X.std(axis=(1, 2), keepdims=True)
    return (X - media) / (desviacion + 1e-08)


# Selección de candidatos P/S


def obtener_picos(vector, top_n):
    distancia_muestras = int(DISTANCIA_MIN_PICOS_SEG * FRECUENCIA_MUESTREO)
    indices, _ = find_peaks(vector, distance=distancia_muestras)
    candidatos = []
    maximo_absoluto = int(np.argmax(vector))
    todos_indices = list(indices)
    if maximo_absoluto not in todos_indices:
        todos_indices.append(maximo_absoluto)
    todos_indices = sorted(
        todos_indices, key=lambda idx: float(vector[idx]), reverse=True
    )
    for idx in todos_indices[:top_n]:
        idx = int(idx)
        prob = float(vector[idx])
        segundos = idx / FRECUENCIA_MUESTREO
        candidatos.append({"sample": idx, "segundos": segundos, "prob": prob})
    return candidatos


def candidato_en_borde(sample):
    segundos = sample / FRECUENCIA_MUESTREO
    limite_final = DURACION_VENTANA - MARGEN_BORDE_SEG
    return segundos < MARGEN_BORDE_SEG or segundos > limite_final


# Selección y validación del par P/S


def seleccionar_mejor_par(prob_p_vector, prob_s_vector):
    picos_p = obtener_picos(prob_p_vector, TOP_PICOS_P)
    picos_s = obtener_picos(prob_s_vector, TOP_PICOS_S)
    pares_validos = []
    for p in picos_p:
        if p["prob"] < UMBRAL_P:
            continue
        if candidato_en_borde(p["sample"]):
            continue
        for s in picos_s:
            if s["prob"] < UMBRAL_S:
                continue
            if candidato_en_borde(s["sample"]):
                continue
            if s["sample"] <= p["sample"]:
                continue
            sp_segundos = s["segundos"] - p["segundos"]
            if sp_segundos < SP_MIN_SEG:
                continue
            score = p["prob"] + s["prob"]
            pares_validos.append(
                {
                    "p_sample": p["sample"],
                    "s_sample": s["sample"],
                    "p_segundos": p["segundos"],
                    "s_segundos": s["segundos"],
                    "sp_segundos": sp_segundos,
                    "prob_p": p["prob"],
                    "prob_s": s["prob"],
                    "score": score,
                }
            )
    if not pares_validos:
        return {
            "encontrado": False,
            "picos_p": picos_p,
            "picos_s": picos_s,
            "numero_pares_validos": 0,
        }
    pares_validos.sort(key=lambda x: x["score"], reverse=True)
    mejor = pares_validos[0]
    return {
        "encontrado": True,
        "mejor": mejor,
        "picos_p": picos_p,
        "picos_s": picos_s,
        "numero_pares_validos": len(pares_validos),
    }


def validar_picker(p_sample, s_sample, prob_p, prob_s):
    p_segundos = p_sample / FRECUENCIA_MUESTREO
    s_segundos = s_sample / FRECUENCIA_MUESTREO
    motivos = []
    p_valida = True
    s_valida = True
    if prob_p < UMBRAL_P:
        p_valida = False
        motivos.append(f"P con confianza baja ({prob_p:.3f} < {UMBRAL_P:.2f})")
    if prob_s < UMBRAL_S:
        s_valida = False
        motivos.append(f"S con confianza baja ({prob_s:.3f} < {UMBRAL_S:.2f})")
    if candidato_en_borde(p_sample):
        p_valida = False
        motivos.append("P demasiado cerca del borde de la ventana")
    if candidato_en_borde(s_sample):
        s_valida = False
        motivos.append("S demasiado cerca del borde de la ventana")
    if s_sample <= p_sample:
        s_valida = False
        motivos.append("Orden fisico invalido: S debe ocurrir despues de P")
    sp_segundos = s_segundos - p_segundos
    if sp_segundos < SP_MIN_SEG:
        s_valida = False
        motivos.append(f"S-P demasiado pequeno ({sp_segundos:.2f}s)")
    valido = p_valida and s_valida
    return {
        "valido": valido,
        "p_valida": p_valida,
        "s_valida": s_valida,
        "motivos": motivos,
    }


# Inferencia e identificación de las llegadas


def procesar_senal(X):
    try:
        if X is None:
            return {"status": "error", "mensaje": "Senal vacia"}
        X = np.asarray(X, dtype=np.float32)
        if X.shape == (3, 6000):
            X = X.T
        if X.shape != SHAPE_ESPERADO:
            return {
                "status": "error",
                "mensaje": f"Shape invalido: {X.shape}. Esperado: {SHAPE_ESPERADO}",
            }
        X_preprocesada = preprocesar_senal(X)
        X_batch = X_preprocesada[np.newaxis, ...]
        X_batch = normalizar_picker(X_batch)
        model = cargar_modelo_picker()
        pred = model(X_batch, training=False).numpy()
        if (
            pred.ndim != 3
            or pred.shape[0] != 1
            or pred.shape[1] != SHAPE_MODELO[0]
            or (pred.shape[2] != 2)
            or (not np.isfinite(pred).all())
            or np.any((pred < 0) | (pred > 1))
        ):
            return {
                "status": "error",
                "mensaje": f"Shape de salida inesperado: {pred.shape}",
            }
        prob_p_vector = pred[0, :, 0]
        prob_s_vector = pred[0, :, 1]
        p_argmax = int(np.argmax(prob_p_vector))
        s_argmax = int(np.argmax(prob_s_vector))
        prob_p_argmax = float(prob_p_vector[p_argmax])
        prob_s_argmax = float(prob_s_vector[s_argmax])
        seleccion = seleccionar_mejor_par(prob_p_vector, prob_s_vector)
        if not seleccion["encontrado"]:
            return {
                "status": "ok",
                "frecuencia_picker_hz": FRECUENCIA_MUESTREO,
                "frecuencia_entrada_hz": FRECUENCIA_ENTRADA,
                "modelo_picker": "CNN dilatada 40 Hz",
                "picker_valido": False,
                "p_valida": False,
                "s_valida": False,
                "p_sample": p_argmax,
                "s_sample": s_argmax,
                "p_segundos": round(p_argmax / FRECUENCIA_MUESTREO, 4),
                "s_segundos": round(s_argmax / FRECUENCIA_MUESTREO, 4),
                "sp_segundos": round((s_argmax - p_argmax) / FRECUENCIA_MUESTREO, 4),
                "prob_p": round(prob_p_argmax, 6),
                "prob_s": round(prob_s_argmax, 6),
                "metodo_seleccion": "sin_par_valido",
                "numero_pares_validos": 0,
                "argmax_p_sample": p_argmax,
                "argmax_s_sample": s_argmax,
                "argmax_prob_p": round(prob_p_argmax, 6),
                "argmax_prob_s": round(prob_s_argmax, 6),
                "highpass_hz": FRECUENCIA_HIGHPASS if USAR_HIGHPASS else None,
                "motivos": [
                    "No se encontro ningun par P/S que cumpliera los criterios de calidad"
                ],
            }
        mejor = seleccion["mejor"]
        p_sample = int(mejor["p_sample"])
        s_sample = int(mejor["s_sample"])
        prob_p = float(mejor["prob_p"])
        prob_s = float(mejor["prob_s"])
        validacion = validar_picker(
            p_sample=p_sample, s_sample=s_sample, prob_p=prob_p, prob_s=prob_s
        )
        p_segundos = p_sample / FRECUENCIA_MUESTREO
        s_segundos = s_sample / FRECUENCIA_MUESTREO
        sp_segundos = s_segundos - p_segundos
        return {
            "status": "ok",
            "frecuencia_picker_hz": FRECUENCIA_MUESTREO,
            "frecuencia_entrada_hz": FRECUENCIA_ENTRADA,
            "modelo_picker": "CNN dilatada 40 Hz",
            "picker_valido": validacion["valido"],
            "p_valida": validacion["p_valida"],
            "s_valida": validacion["s_valida"],
            "p_sample": p_sample,
            "s_sample": s_sample,
            "p_segundos": round(p_segundos, 4),
            "s_segundos": round(s_segundos, 4),
            "sp_segundos": round(sp_segundos, 4),
            "prob_p": round(prob_p, 6),
            "prob_s": round(prob_s, 6),
            "score_par": round(mejor["score"], 6),
            "metodo_seleccion": "multi_pico",
            "numero_pares_validos": seleccion["numero_pares_validos"],
            "argmax_p_sample": p_argmax,
            "argmax_s_sample": s_argmax,
            "argmax_p_segundos": round(p_argmax / FRECUENCIA_MUESTREO, 4),
            "argmax_s_segundos": round(s_argmax / FRECUENCIA_MUESTREO, 4),
            "argmax_prob_p": round(prob_p_argmax, 6),
            "argmax_prob_s": round(prob_s_argmax, 6),
            "highpass_hz": FRECUENCIA_HIGHPASS if USAR_HIGHPASS else None,
            "motivos": validacion["motivos"],
        }
    except Exception as e:
        return {"status": "error", "mensaje": f"{type(e).__name__}: {e}"}
