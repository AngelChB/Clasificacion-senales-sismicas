# Clasificación de archivos como sismo o ruido

import os
import threading
import numpy as np
from servicios.archivo_igp import preparar_archivo

_MODEL_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "modelos", "mejor_modelo.keras"
)

_model = None

_model_lock = threading.Lock()

# Carga del modelo de detección


def _cargar_modelo():
    global _model
    if _model is None:
        import tensorflow as tf

        _model = tf.keras.models.load_model(_MODEL_PATH, compile=False)
    return _model


# Procesamiento del archivo


def procesar(archivo_path):
    try:
        ventanas, inicios, metadata = preparar_archivo(archivo_path)
        if np.any(np.max(np.std(ventanas, axis=1), axis=1) < 1e-08):
            raise ValueError(
                "Hay una ventana sin variación en ninguna componente; no se puede clasificar."
            )
        media = ventanas.mean(axis=(1, 2), keepdims=True)
        desviacion = ventanas.std(axis=(1, 2), keepdims=True)
        entradas = (ventanas - media) / (desviacion + 1e-08)
        with _model_lock:
            pred = np.asarray(
                _cargar_modelo().predict(entradas, batch_size=16, verbose=0)
            ).reshape(-1)
        if (
            len(pred) != len(ventanas)
            or not np.isfinite(pred).all()
            or np.any((pred < 0) | (pred > 1))
        ):
            raise ValueError(
                "El modelo no devolvió probabilidades válidas para todas las ventanas."
            )
        filas = [
            dict(
                inicio_segundos=float(inicio),
                fin_segundos=float(inicio + 60),
                clase="Sismo" if p >= 0.5 else "Ruido",
                probabilidad_sismo=float(p),
                probabilidad_ruido=float(1 - p),
            )
            for inicio, p in zip(inicios, pred)
        ]
        positivos = int(np.count_nonzero(pred >= 0.5))
        maximo = float(pred.max())
        return dict(
            status="ok",
            clase="Sismo" if positivos else "Ruido",
            probabilidad_sismo=maximo,
            probabilidad_ruido=1 - maximo,
            ventanas=filas,
            total_ventanas=len(filas),
            ventanas_sismo=positivos,
            ventanas_ruido=len(filas) - positivos,
            metadata=metadata,
            resumen=(
                "El detector clasificó como sismo al menos una ventana."
                if positivos
                else "El detector clasificó todas las ventanas analizadas como ruido."
            ),
            criterio="Umbral 0.50 por ventana. Este análisis manual no aplica la confirmación 3/3 del monitor en vivo.",
        )
    except Exception as exc:
        return {"status": "error", "mensaje": f"No se pudo analizar el archivo: {exc}"}
