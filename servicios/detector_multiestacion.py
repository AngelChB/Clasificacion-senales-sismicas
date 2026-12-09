# Detección de sismos por estación

import os
import numpy as np
import tensorflow as tf
from servicios.multiestacion import ESTACIONES

RUTA_MODELO = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "modelos",
    "mejor_modelo.keras",
)

THRESHOLD = 0.5

VENTANAS_CONFIRMACION = 3

SHAPE_ESPERADO = (6000, 3)

MODO_PREPROCESAMIENTO_POR_ESTACION = {
    "EC.ARNL": "C",
    "EC.COHC": "C",
    "II.NNA.00": "C",
    "GT.LPAZ.00": "C",
    "IU.OTAV.00": "A",
    "C1.AP01": "C",
    "C.GO01": "C",
}

PREPROCESAMIENTO_A = "A"

PREPROCESAMIENTO_C = "C"

SHAPE_ENTRADA_MODELO = (1, 6000, 3)


def _modo_preprocesamiento_estacion(id_estacion):
    return MODO_PREPROCESAMIENTO_POR_ESTACION.get(id_estacion)


def _preparar_x_modelo(X_arr, modo):
    if X_arr.shape != SHAPE_ESPERADO:
        return (None, f"Shape invalido: {X_arr.shape}. Esperado: {SHAPE_ESPERADO}")
    if X_arr.dtype != np.float32:
        return (None, "senal no es float32")
    if not np.all(np.isfinite(X_arr)):
        return (None, "valores no finitos (NaN/Inf)")
    if modo == PREPROCESAMIENTO_A:
        X_d = X_arr[None, ...]
        media = X_d.mean(axis=(1, 2), keepdims=True)
        desviacion = X_d.std(axis=(1, 2), keepdims=True)
        X_modelo = (X_d - media) / (desviacion + 1e-08)
    elif modo == PREPROCESAMIENTO_C:
        media = X_arr.mean(axis=0, keepdims=True)
        desviacion = X_arr.std(axis=0, keepdims=True)
        X_canal = (X_arr - media) / (desviacion + 1e-08)
        X_modelo = X_canal[None, ...]
    else:
        return (None, f"modo de preprocesamiento invalido: {modo}")
    if X_modelo.shape != SHAPE_ENTRADA_MODELO:
        return (
            None,
            f"Shape de entrada al modelo invalido: {X_modelo.shape}. Esperado: {SHAPE_ENTRADA_MODELO}",
        )
    if X_modelo.dtype != np.float32:
        return (None, "entrada al modelo no es float32")
    if not np.all(np.isfinite(X_modelo)):
        return (None, "entrada al modelo con valores no finitos (NaN/Inf)")
    return (X_modelo, None)


class DetectorMultiEstacion:

    def __init__(self, estaciones=None):
        self.estaciones = estaciones if estaciones is not None else ESTACIONES
        self.model = None
        self.estado = {}
        for id_estacion in self.estaciones:
            self.estado[id_estacion] = {
                "ultimo_fin": None,
                "consecutivas_sismo": 0,
                "evento_activo": False,
                "eventos_confirmados": 0,
            }
        self._log_preprocesamiento_emitido = set()

    def _cargar_modelo(self):
        if self.model is None:
            print("Cargando detector...")
            self.model = tf.keras.models.load_model(RUTA_MODELO, compile=False)
            print("Detector cargado OK")
        return self.model

    def procesar_ventana(self, id_estacion, X, inicio_utc, fin_utc):
        if not id_estacion:
            return {
                "status": "error",
                "estacion": id_estacion,
                "motivo": "id_estacion vacio",
            }
        if id_estacion not in self.estado:
            return {
                "status": "error",
                "estacion": id_estacion,
                "motivo": "estacion no registrada",
            }
        if X is None:
            return {
                "status": "error",
                "estacion": id_estacion,
                "motivo": "senal X es None",
            }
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
        estado = self.estado[id_estacion]
        ultimo = estado["ultimo_fin"]
        if ultimo is not None and fin_utc <= ultimo:
            return {
                "status": "ok",
                "estacion": id_estacion,
                "probabilidad_sismo": None,
                "probabilidad_ruido": None,
                "positivo": False,
                "consecutivas": estado["consecutivas_sismo"],
                "clasificacion": None,
                "evento_confirmado": False,
                "evento_nuevo": False,
                "inicio_utc": inicio_utc,
                "fin_utc": fin_utc,
                "procesado": False,
            }
        estado["ultimo_fin"] = fin_utc
        modo = _modo_preprocesamiento_estacion(id_estacion)
        if modo is None:
            return {
                "status": "error",
                "estacion": id_estacion,
                "motivo": "estacion sin modo de preprocesamiento en MODO_PREPROCESAMIENTO_POR_ESTACION",
            }
        X_modelo, motivo_pre = _preparar_x_modelo(X_arr, modo)
        if X_modelo is None:
            return {"status": "error", "estacion": id_estacion, "motivo": motivo_pre}
        if id_estacion not in self._log_preprocesamiento_emitido:
            self._log_preprocesamiento_emitido.add(id_estacion)
            print(f"  {id_estacion} | preprocesamiento={modo}")
        model = self._cargar_modelo()
        pred = model.predict(X_modelo, verbose=0)
        prob_sismo = float(pred[0][0])
        prob_sismo = float(np.clip(prob_sismo, 0.0, 1.0))
        prob_ruido = 1.0 - prob_sismo
        positivo = prob_sismo >= THRESHOLD
        evento_confirmado = False
        evento_nuevo = False
        if not positivo:
            estado["consecutivas_sismo"] = 0
            estado["evento_activo"] = False
            clasificacion = "RUIDO"
        else:
            estado["consecutivas_sismo"] = min(
                estado["consecutivas_sismo"] + 1, VENTANAS_CONFIRMACION
            )
            consecutivas = estado["consecutivas_sismo"]
            if consecutivas >= VENTANAS_CONFIRMACION:
                clasificacion = "SISMO CONFIRMADO"
                evento_confirmado = True
                if not estado["evento_activo"]:
                    evento_nuevo = True
                    estado["evento_activo"] = True
                    estado["eventos_confirmados"] = estado["eventos_confirmados"] + 1
            else:
                clasificacion = (
                    f"POSIBLE SISMO ({consecutivas}/{VENTANAS_CONFIRMACION})"
                )
        return {
            "status": "ok",
            "estacion": id_estacion,
            "probabilidad_sismo": prob_sismo,
            "probabilidad_ruido": prob_ruido,
            "positivo": positivo,
            "consecutivas": estado["consecutivas_sismo"],
            "clasificacion": clasificacion,
            "evento_confirmado": evento_confirmado,
            "evento_nuevo": evento_nuevo,
            "inicio_utc": inicio_utc,
            "fin_utc": fin_utc,
            "procesado": True,
        }

    def ver_estado(self, id_estacion=None):
        if id_estacion is None:
            return dict(self.estado)
        if id_estacion not in self.estado:
            return {
                "estacion": id_estacion,
                "estado": None,
                "motivo": "estacion no registrada",
            }
        return {"estacion": id_estacion, "estado": dict(self.estado[id_estacion])}
