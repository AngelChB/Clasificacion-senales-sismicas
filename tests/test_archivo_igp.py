import numpy as np
import pytest

from servicios.archivo_igp import leer_igp, preparar_archivo


def escribir_igp(ruta, muestras, fs=100, cabecera_igp=True, declaradas=None):
    """Crea un registro .txt como los del IGP: Z=1, N=2, E=3 en cada fila."""
    declaradas = muestras if declaradas is None else declaradas
    lineas = []
    if cabecera_igp:
        lineas.append("INSTITUTO GEOFISICO DEL PERU")
    lineas += [
        "CODIGO: ABC1",
        "NOMBRE: Estacion de prueba",
        f"MUESTREO: {fs} Hz",
        f"NUMERO DE MUESTRAS: {declaradas}",
        "TIEMPO DE INICIO: 2026-01-01 00:00:00",
        "UNIDADES: cm/s2",
        "Z N E",
    ]
    lineas += ["1.0 2.0 3.0"] * muestras
    ruta.write_text("\n".join(lineas), encoding="utf-8")
    return ruta


def test_lee_registro_y_ordena_componentes_como_e_n_z(tmp_path):
    ruta = escribir_igp(tmp_path / "a.txt", 6500)
    datos, meta = leer_igp(ruta)
    assert datos.shape == (6500, 3)
    assert datos.dtype == np.float32
    # El archivo trae Z, N, E; el modelo espera E, N, Z.
    assert (datos[0] == [3.0, 2.0, 1.0]).all()
    assert meta["estacion"] == "ABC1"
    assert meta["orden_original"] == "Z / N / E"
    assert meta["orden_modelo"] == "E / N / Z"
    assert meta["frecuencia_original_hz"] == 100


def test_remuestrea_a_100_hz(tmp_path):
    # 64 s a 50 Hz deben convertirse en 64 s a 100 Hz.
    ruta = escribir_igp(tmp_path / "b.txt", 3200, fs=50)
    datos, meta = leer_igp(ruta)
    assert datos.shape == (6400, 3)
    assert meta["duracion_segundos"] == pytest.approx(64.0)


def test_rechaza_archivo_que_no_es_del_igp(tmp_path):
    ruta = escribir_igp(tmp_path / "c.txt", 6500, cabecera_igp=False)
    with pytest.raises(ValueError, match="IGP"):
        leer_igp(ruta)


def test_rechaza_registro_menor_a_60_segundos(tmp_path):
    ruta = escribir_igp(tmp_path / "d.txt", 5000)
    with pytest.raises(ValueError, match="60 segundos"):
        leer_igp(ruta)


def test_rechaza_cantidad_de_muestras_distinta_a_la_declarada(tmp_path):
    ruta = escribir_igp(tmp_path / "e.txt", 6500, declaradas=7000)
    with pytest.raises(ValueError, match="declara"):
        leer_igp(ruta)


def test_ventanas_de_60_s_con_avance_de_5_s(tmp_path):
    ruta = escribir_igp(tmp_path / "f.txt", 6700)
    ventanas, inicios, meta = preparar_archivo(ruta)
    assert ventanas.shape == (2, 6000, 3)
    assert list(inicios) == [0.0, 5.0]
    assert meta["paso_segundos"] == 5
    # Los últimos 2 s no completan una ventana y no se rellenan con ceros.
    assert meta["cola_no_analizada_segundos"] == pytest.approx(2.0)


def test_npy_con_componentes_en_filas_se_transpone(tmp_path):
    ruta = tmp_path / "g.npy"
    np.save(ruta, np.ones((3, 6000), dtype=np.float32))
    ventanas, inicios, meta = preparar_archivo(ruta)
    assert ventanas.shape == (1, 6000, 3)
    assert meta["formato"] == "NPY"


def test_npy_con_forma_incorrecta_se_rechaza(tmp_path):
    ruta = tmp_path / "h.npy"
    np.save(ruta, np.ones((100, 3), dtype=np.float32))
    with pytest.raises(ValueError, match="6000, 3"):
        preparar_archivo(ruta)


def test_npy_con_valores_no_finitos_se_rechaza(tmp_path):
    ruta = tmp_path / "i.npy"
    datos = np.ones((6000, 3), dtype=np.float32)
    datos[10, 1] = np.nan
    np.save(ruta, datos)
    with pytest.raises(ValueError, match="NaN"):
        preparar_archivo(ruta)


def test_extension_no_soportada_se_rechaza(tmp_path):
    ruta = tmp_path / "j.csv"
    ruta.write_text("1,2,3")
    with pytest.raises(ValueError, match="TXT"):
        preparar_archivo(ruta)
