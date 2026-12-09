import json

import numpy as np
import pandas as pd
import pytest

from servicios import markov_peru

ZONAS = ("NORTE", "CENTRO", "SUR")
NIVELES = ("BAJA", "MEDIA", "ALTA")
# Rango de latitudes de cada zona: norte >= -7, centro entre -13 y -7, sur < -13.
LATITUDES = {"NORTE": (-6.0, -1.0), "CENTRO": (-12.0, -8.0), "SUR": (-18.0, -14.0)}


def catalogo_sintetico(hasta="2026-02-28", semilla=0, cada_dias=1):
    """Catálogo inventado, con eventos en las tres zonas desde 2011."""
    rng = np.random.default_rng(semilla)
    filas = []
    for dia in pd.date_range("2011-01-01", hasta, freq=f"{cada_dias}D"):
        for zona, (lat_min, lat_max) in LATITUDES.items():
            for _ in range(rng.integers(0, 3)):
                filas.append(
                    {
                        "fecha UTC": dia,
                        "latitud (º)": rng.uniform(lat_min, lat_max),
                        "longitud (º)": rng.uniform(-80.0, -70.0),
                        "magnitud (M)": rng.uniform(3.5, 6.5),
                    }
                )
    return pd.DataFrame(filas)


@pytest.fixture
def pronostico(tmp_path, monkeypatch):
    """Ejecuta el cálculo apuntando a una carpeta temporal.

    Así la prueba nunca toca el pronóstico real de la carpeta data/.
    """
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(markov_peru, "BASE_DIR", tmp_path)
    resultado = markov_peru.actualizar_pronostico_markov(
        datos=catalogo_sintetico(), fecha_corte="2026-02-28"
    )
    return resultado, tmp_path / "data" / "pronostico_markov.json"


def test_entrega_las_tres_zonas_con_ambos_horizontes(pronostico):
    resultado, _ = pronostico
    assert tuple(resultado["zonas"]) == ZONAS
    for zona in ZONAS:
        datos = resultado["zonas"][zona]
        assert datos["estado_actual"] in NIVELES
        assert set(datos["1_dia"]) == set(NIVELES)
        assert set(datos["7_dias"]) == set(NIVELES)


@pytest.mark.parametrize("horizonte", ["1_dia", "7_dias"])
def test_las_probabilidades_de_cada_zona_suman_100(pronostico, horizonte):
    resultado, _ = pronostico
    for zona in ZONAS:
        probabilidades = resultado["zonas"][zona][horizonte].values()
        assert all(0 <= p <= 100 for p in probabilidades)
        assert sum(probabilidades) == pytest.approx(100, abs=0.1)


def test_los_umbrales_de_actividad_estan_ordenados(pronostico):
    resultado, _ = pronostico
    for zona in ZONAS:
        assert resultado["zonas"][zona]["umbral_t1"] <= resultado["zonas"][zona]["umbral_t2"]


def test_la_fecha_base_es_el_ultimo_dia_del_pronostico(pronostico):
    resultado, _ = pronostico
    assert resultado["fecha"] == "2026-02-28"
    assert resultado["periodo_entrenamiento"] == "2011-2024"


def test_guarda_un_json_valido_en_la_carpeta_data(pronostico):
    resultado, ruta = pronostico
    assert ruta.exists()
    assert not ruta.with_name(ruta.name + ".tmp").exists()
    guardado = json.loads(ruta.read_text(encoding="utf-8"))
    assert guardado["zonas"] == resultado["zonas"]


def test_incluye_la_metadata_recibida(tmp_path, monkeypatch):
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(markov_peru, "BASE_DIR", tmp_path)
    resultado = markov_peru.actualizar_pronostico_markov(
        datos=catalogo_sintetico(),
        fecha_corte="2026-02-28",
        metadata={"fuente_actualizacion": "IGP/CENSIS"},
    )
    assert resultado["fuente_actualizacion"] == "IGP/CENSIS"


def test_rechaza_un_catalogo_con_dias_posteriores_al_corte(tmp_path, monkeypatch):
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(markov_peru, "BASE_DIR", tmp_path)
    with pytest.raises(ValueError, match="posteriores"):
        markov_peru.actualizar_pronostico_markov(
            datos=catalogo_sintetico(hasta="2026-03-10"), fecha_corte="2026-02-28"
        )
    assert not (tmp_path / "data" / "pronostico_markov.json").exists()


def calcular(tmp_path, monkeypatch, catalogo):
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(markov_peru, "BASE_DIR", tmp_path)
    return markov_peru.actualizar_pronostico_markov(
        datos=catalogo, fecha_corte="2026-02-28"
    )


def catalogo_con_sismos_fuertes_el_ultimo_dia(latitudes):
    """Catálogo tranquilo y, el último día, un sismo de M 8 en cada latitud dada."""
    base = catalogo_sintetico(hasta="2026-02-27", cada_dias=3)
    fuertes = pd.DataFrame(
        [
            {
                "fecha UTC": pd.Timestamp("2026-02-28"),
                "latitud (º)": lat,
                "longitud (º)": -75.0,
                "magnitud (M)": 8.0,
            }
            for lat in latitudes
        ]
    )
    return pd.concat([base, fuertes], ignore_index=True)


@pytest.mark.parametrize(
    "latitudes, zonas_en_alta",
    [
        # Norte desde -7 (inclusive) y sur por debajo de -13.
        ((-7.0, -13.01), {"NORTE", "SUR"}),
        # Centro: justo por debajo de -7 y desde -13 (inclusive).
        ((-7.01, -13.0), {"CENTRO"}),
    ],
)
def test_asigna_cada_sismo_a_su_zona_segun_la_latitud(
    tmp_path, monkeypatch, latitudes, zonas_en_alta
):
    catalogo = catalogo_con_sismos_fuertes_el_ultimo_dia(latitudes)
    resultado = calcular(tmp_path, monkeypatch, catalogo)
    for zona in ZONAS:
        esperado = "ALTA" if zona in zonas_en_alta else "BAJA"
        assert resultado["zonas"][zona]["estado_actual"] == esperado, zona
