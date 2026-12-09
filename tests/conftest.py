"""Preparación común de las pruebas.

Las pruebas verifican la lógica del proyecto sin cargar los modelos. Por eso
TensorFlow se sustituye siempre por un módulo vacío, y ObsPy solo si no está
instalado. Así corren en pocos segundos y sin conexión a internet.
"""

import sys
import types


def _modulo(nombre, **atributos):
    modulo = types.ModuleType(nombre)
    modulo.__dict__.update(atributos)
    sys.modules[nombre] = modulo
    return modulo


def _cargar_modelo_no_disponible(*args, **kwargs):
    raise RuntimeError("Las pruebas no cargan modelos reales.")


_modulo(
    "tensorflow",
    keras=types.SimpleNamespace(
        models=types.SimpleNamespace(load_model=_cargar_modelo_no_disponible)
    ),
)

try:
    import obspy  # noqa: F401
    import obspy.clients.seedlink.easyseedlink  # noqa: F401
except ImportError:
    _modulo("obspy", UTCDateTime=type("UTCDateTime", (), {}))
    _modulo("obspy.clients")
    _modulo("obspy.clients.seedlink")
    _modulo(
        "obspy.clients.seedlink.easyseedlink",
        EasySeedLinkClient=type("EasySeedLinkClient", (), {}),
    )
