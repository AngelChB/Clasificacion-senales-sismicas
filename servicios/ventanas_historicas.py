# Construcción de ventanas para la demostración histórica

import numpy as np
from servicios.stream_continuo import FRECUENCIA_TARGET
from servicios.detector_multiestacion import SHAPE_ESPERADO


def generar_ventanas(origen, config):
    inicio = origen - config["pre_segundos"]
    fin = origen + config["post_segundos"]
    ventanas = []
    paso = config["paso_segundos"]
    duracion = config["window_segundos"]
    actual = inicio
    while actual + duracion <= fin + 1e-09:
        ventanas.append((actual, actual + duracion))
        actual = actual + paso
    return ventanas


def construir_ventana(canales_datos, canales_orden, ws, we, duracion_segundos):
    n_target = int(round(duracion_segundos * FRECUENCIA_TARGET))
    ws_f = float(ws.timestamp)
    we_f = float(we.timestamp)
    tiempo_objetivo = ws_f + np.arange(n_target, dtype=np.float64) / FRECUENCIA_TARGET
    columnas = []
    for canal in canales_orden:
        tiempos, datos = canales_datos.get(canal, (None, None))
        if tiempos is None or datos is None:
            return None
        if tiempos[0] > ws_f or tiempos[-1] < we_f:
            return None
        valores = np.interp(tiempo_objetivo, tiempos, datos)
        if not np.all(np.isfinite(valores)):
            return None
        columnas.append(valores)
    X = np.column_stack(columnas)
    X = X.astype(np.float32, copy=False)
    if X.shape != SHAPE_ESPERADO:
        return None
    if not np.all(np.isfinite(X)):
        return None
    return X
