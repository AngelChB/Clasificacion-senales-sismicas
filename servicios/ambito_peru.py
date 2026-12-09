# Identificación de registros de Perú

import unicodedata


def es_lugar_peru(lugar):
    if not isinstance(lugar, str):
        return False
    texto = unicodedata.normalize("NFKD", lugar)
    texto = (
        "".join((c for c in texto if not unicodedata.combining(c))).strip().casefold()
    )
    return (
        texto == "peru"
        or texto.endswith(", peru")
        or texto.endswith("coast of peru")
        or (texto in ("northern peru", "central peru", "southern peru"))
    )
