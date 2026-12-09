from datetime import datetime, timedelta

import numpy as np
import pytest

from servicios import detector_multiestacion as dm
from servicios.detector_multiestacion import DetectorMultiEstacion

ESTACION = "EC.ARNL"
SENAL = np.zeros((6000, 3), dtype=np.float32)
T0 = datetime(2026, 1, 1)


class ModeloFalso:
    """Devuelve una probabilidad de sismo por cada ventana, en orden."""

    def __init__(self, probabilidades):
        self.probabilidades = list(probabilidades)

    def predict(self, entrada, verbose=0):
        return np.array([[self.probabilidades.pop(0)]])


def detector_con(probabilidades):
    detector = DetectorMultiEstacion(estaciones={ESTACION: {}})
    detector.model = ModeloFalso(probabilidades)
    return detector


def ventanas(detector, cantidad, desde=0):
    """Procesa ventanas consecutivas de 60 s y devuelve los resultados."""
    resultados = []
    for i in range(desde, desde + cantidad):
        inicio = T0 + timedelta(seconds=60 * i)
        resultados.append(
            detector.procesar_ventana(
                ESTACION, SENAL, inicio, inicio + timedelta(seconds=60)
            )
        )
    return resultados


def test_una_ventana_de_ruido_se_clasifica_como_ruido():
    (r,) = ventanas(detector_con([0.1]), 1)
    assert r["status"] == "ok"
    assert r["clasificacion"] == "RUIDO"
    assert r["probabilidad_ruido"] == pytest.approx(0.9)
    assert r["consecutivas"] == 0


def test_el_umbral_es_0_5_e_incluye_el_valor_exacto():
    (r,) = ventanas(detector_con([0.5]), 1)
    assert r["positivo"] is True
    assert r["clasificacion"] == "POSIBLE SISMO (1/3)"


def test_se_confirma_con_tres_ventanas_seguidas():
    r1, r2, r3 = ventanas(detector_con([0.9, 0.9, 0.9]), 3)
    assert r1["clasificacion"] == "POSIBLE SISMO (1/3)"
    assert r2["clasificacion"] == "POSIBLE SISMO (2/3)"
    assert r3["clasificacion"] == "SISMO CONFIRMADO"
    assert [r["evento_confirmado"] for r in (r1, r2, r3)] == [False, False, True]
    assert r3["evento_nuevo"] is True


def test_un_evento_largo_se_cuenta_una_sola_vez():
    detector = detector_con([0.9] * 5)
    resultados = ventanas(detector, 5)
    assert sum(r["evento_nuevo"] for r in resultados) == 1
    assert resultados[4]["evento_confirmado"] is True
    assert resultados[4]["consecutivas"] == dm.VENTANAS_CONFIRMACION
    assert detector.estado[ESTACION]["eventos_confirmados"] == 1


def test_una_ventana_de_ruido_reinicia_la_confirmacion():
    # Dos positivas, una de ruido y otras dos positivas: nunca llega a 3 seguidas.
    resultados = ventanas(detector_con([0.9, 0.9, 0.1, 0.9, 0.9]), 5)
    assert not any(r["evento_confirmado"] for r in resultados)
    assert resultados[2]["clasificacion"] == "RUIDO"
    assert resultados[4]["clasificacion"] == "POSIBLE SISMO (2/3)"


def test_un_segundo_evento_despues_del_ruido_se_cuenta_aparte():
    detector = detector_con([0.9, 0.9, 0.9, 0.1, 0.9, 0.9, 0.9])
    resultados = ventanas(detector, 7)
    assert sum(r["evento_nuevo"] for r in resultados) == 2
    assert detector.estado[ESTACION]["eventos_confirmados"] == 2


def test_una_ventana_repetida_no_se_procesa_dos_veces():
    detector = detector_con([0.9])
    (primera,) = ventanas(detector, 1)
    repetida = detector.procesar_ventana(
        ESTACION, SENAL, T0, T0 + timedelta(seconds=60)
    )
    assert primera["procesado"] is True
    assert repetida["procesado"] is False
    assert repetida["probabilidad_sismo"] is None
    assert detector.estado[ESTACION]["consecutivas_sismo"] == 1


def test_cada_estacion_lleva_su_propia_cuenta():
    detector = DetectorMultiEstacion(estaciones={ESTACION: {}, "EC.COHC": {}})
    detector.model = ModeloFalso([0.9, 0.1])
    detector.procesar_ventana(ESTACION, SENAL, T0, T0 + timedelta(seconds=60))
    detector.procesar_ventana("EC.COHC", SENAL, T0, T0 + timedelta(seconds=60))
    assert detector.estado[ESTACION]["consecutivas_sismo"] == 1
    assert detector.estado["EC.COHC"]["consecutivas_sismo"] == 0


@pytest.mark.parametrize(
    "estacion, senal, inicio, fin, motivo",
    [
        ("", SENAL, T0, T0, "vacio"),
        ("ZZ.NOEXISTE", SENAL, T0, T0, "no registrada"),
        (ESTACION, None, T0, T0, "None"),
        (ESTACION, SENAL, None, T0, "inicio_utc"),
        (ESTACION, SENAL, T0, None, "fin_utc"),
        (ESTACION, np.zeros((100, 3)), T0, T0, "Shape invalido"),
    ],
)
def test_entradas_invalidas_devuelven_error_sin_llamar_al_modelo(
    estacion, senal, inicio, fin, motivo
):
    detector = detector_con([])  # si llamara al modelo, fallaría
    r = detector.procesar_ventana(estacion, senal, inicio, fin)
    assert r["status"] == "error"
    assert motivo in r["motivo"]


def test_estacion_sin_modo_de_preprocesamiento_devuelve_error():
    detector = DetectorMultiEstacion(estaciones={"XX.SINMODO": {}})
    detector.model = ModeloFalso([])
    r = detector.procesar_ventana("XX.SINMODO", SENAL, T0, T0 + timedelta(seconds=60))
    assert r["status"] == "error"
    assert "preprocesamiento" in r["motivo"]


# Preparación de la señal antes del modelo


def senal_aleatoria(semilla=0):
    rng = np.random.default_rng(semilla)
    base = rng.normal(5.0, 3.0, size=(6000, 3))
    base[:, 1] *= 10  # un canal con mucha más amplitud que los otros
    return base.astype(np.float32)


def test_modo_c_normaliza_cada_canal_por_separado():
    x, motivo = dm._preparar_x_modelo(senal_aleatoria(), dm.PREPROCESAMIENTO_C)
    assert motivo is None
    assert x.shape == (1, 6000, 3)
    assert np.allclose(x[0].mean(axis=0), 0, atol=1e-3)
    assert np.allclose(x[0].std(axis=0), 1, atol=1e-3)


def test_modo_a_normaliza_con_la_media_y_desviacion_de_toda_la_ventana():
    x, motivo = dm._preparar_x_modelo(senal_aleatoria(), dm.PREPROCESAMIENTO_A)
    assert motivo is None
    assert x.mean() == pytest.approx(0, abs=1e-3)
    assert x.std() == pytest.approx(1, abs=1e-3)
    # A diferencia del modo C, los canales conservan su amplitud relativa.
    assert x[0, :, 1].std() > 2 * x[0, :, 0].std()


@pytest.mark.parametrize(
    "senal, texto",
    [
        (np.zeros((10, 3), dtype=np.float32), "Shape invalido"),
        (np.zeros((6000, 3), dtype=np.float64), "float32"),
        (np.full((6000, 3), np.nan, dtype=np.float32), "no finitos"),
        (np.full((6000, 3), np.inf, dtype=np.float32), "no finitos"),
    ],
)
def test_la_preparacion_rechaza_senales_invalidas(senal, texto):
    x, motivo = dm._preparar_x_modelo(senal, dm.PREPROCESAMIENTO_C)
    assert x is None
    assert texto in motivo


def test_la_preparacion_rechaza_un_modo_desconocido():
    x, motivo = dm._preparar_x_modelo(senal_aleatoria(), "Z")
    assert x is None
    assert "modo" in motivo
