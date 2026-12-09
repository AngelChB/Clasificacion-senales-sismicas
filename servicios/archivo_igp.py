# Lectura de archivos y preparación de ventanas

from fractions import Fraction
from pathlib import Path
import io
import re
import unicodedata
import numpy as np
from scipy.signal import resample_poly


def _sin_acentos(texto):
    return "".join(
        (
            c
            for c in unicodedata.normalize("NFKD", texto)
            if not unicodedata.combining(c)
        )
    )


def leer_igp(ruta):
    contenido = Path(ruta).read_bytes()
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = contenido.decode("cp1252")
    lineas = texto.splitlines()
    if "INSTITUTO GEOFISICO DEL PERU" not in _sin_acentos(texto[:500]).upper():
        raise ValueError(
            "El TXT debe ser un registro del IGP con cabecera, muestreo y tres componentes."
        )
    cabecera = {}
    inicio_datos = None
    orden = None
    for i, linea in enumerate(lineas):
        columnas = linea.upper().split()
        if len(columnas) == 3 and set(columnas) == {"E", "N", "Z"}:
            inicio_datos, orden = (i + 1, columnas)
            break
        if ":" in linea:
            clave, valor = linea.split(":", 1)
            cabecera[_sin_acentos(clave).strip().upper()] = valor.strip()
    if inicio_datos is None:
        raise ValueError("No se encontró la fila de componentes Z N E del registro.")

    def numero(clave):
        patron = re.match("[-+]?\\d+(?:\\.\\d+)?", cabecera.get(clave, ""))
        if not patron:
            raise ValueError("Falta un valor válido de " + clave + " en la cabecera.")
        return float(patron.group())

    fs = numero("MUESTREO")
    n = numero("NUMERO DE MUESTRAS")
    if not 0 < fs <= 2000 or not n.is_integer() or n <= 0:
        raise ValueError(
            "La frecuencia o el número de muestras del registro no es válido."
        )
    try:
        datos = np.loadtxt(
            io.StringIO("\n".join(lineas[inicio_datos:])), dtype=np.float32, ndmin=2
        )
    except ValueError as exc:
        raise ValueError(
            "La tabla debe contener únicamente tres columnas numéricas de la señal."
        ) from exc
    if datos.shape != (int(n), 3):
        raise ValueError(
            f"La cabecera declara {int(n)} muestras de tres componentes, pero se leyeron {datos.shape}."
        )
    if not np.isfinite(datos).all():
        raise ValueError("La señal contiene valores NaN o infinitos.")
    if len(datos) / fs < 60:
        raise ValueError(
            "El registro debe contener al menos 60 segundos completos; no se rellena con ceros."
        )
    datos = datos[:, [orden.index(c) for c in ("E", "N", "Z")]]
    factor = (Fraction(100) / Fraction(str(fs))).limit_denominator(10000)
    if fs != 100:
        datos = resample_poly(
            datos, factor.numerator, factor.denominator, axis=0
        ).astype(np.float32)
    meta = {
        "formato": "TXT IGP",
        "estacion": cabecera.get("CODIGO", "No indicada"),
        "nombre_estacion": cabecera.get("NOMBRE", ""),
        "frecuencia_original_hz": fs,
        "frecuencia_modelo_hz": 100,
        "muestras_originales": int(n),
        "duracion_segundos": int(n) / fs,
        "orden_original": " / ".join(orden),
        "orden_modelo": "E / N / Z",
        "inicio_utc": cabecera.get("TIEMPO DE INICIO", ""),
        "unidades": cabecera.get("UNIDADES", "No indicadas"),
        "advertencia": "Prueba exploratoria con aceleración del IGP. El remuestreo y la normalización no igualan las características de estos registros a las del entrenamiento; la clasificación puede fallar.",
    }
    return (datos, meta)


def preparar_archivo(ruta):
    extension = Path(ruta).suffix.lower()
    if extension == ".txt":
        datos, meta = leer_igp(ruta)
        inicios = list(range(0, len(datos) - 6000 + 1, 500))
        ventanas = np.stack([datos[i : i + 6000] for i in inicios])
        meta.update(
            paso_segundos=5,
            duracion_ventana_segundos=60,
            cola_no_analizada_segundos=(len(datos) - (inicios[-1] + 6000)) / 100,
        )
        return (ventanas, np.array(inicios, dtype=float) / 100, meta)
    if extension != ".npy":
        raise ValueError(
            "Use un TXT del IGP o un NPY con una señal de forma (6000, 3)."
        )
    datos = np.load(ruta, allow_pickle=False)
    if datos.shape in ((1, 6000, 3), (1, 3, 6000)):
        datos = datos[0]
    if datos.shape == (3, 6000):
        datos = datos.T
    if (
        datos.shape != (6000, 3)
        or not np.issubdtype(datos.dtype, np.number)
        or np.iscomplexobj(datos)
    ):
        raise ValueError(
            "El NPY debe contener una señal numérica real de forma (6000, 3), en orden E/N/Z y a 100 Hz."
        )
    datos = datos.astype(np.float32)
    if not np.isfinite(datos).all():
        raise ValueError("La señal contiene valores NaN o infinitos.")
    return (
        datos[None],
        np.array([0.0]),
        {
            "formato": "NPY",
            "frecuencia_modelo_hz": 100,
            "duracion_segundos": 60,
            "orden_modelo": "E / N / Z",
            "paso_segundos": 0,
            "duracion_ventana_segundos": 60,
            "cola_no_analizada_segundos": 0,
            "advertencia": "El NPY no contiene metadatos: se asume que la señal ya está a 100 Hz y en orden E/N/Z.",
        },
    )
