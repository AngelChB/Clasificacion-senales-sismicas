import pytest

from servicios.ambito_peru import es_lugar_peru


@pytest.mark.parametrize(
    "lugar",
    [
        "Peru",
        "  PERU ",
        "Perú",
        "45 km SW of Arequipa, Peru",
        "off the coast of Peru",
        "Northern Peru",
        "central peru",
        "Southern Peru",
    ],
)
def test_reconoce_lugares_de_peru(lugar):
    assert es_lugar_peru(lugar)


@pytest.mark.parametrize(
    "lugar",
    [
        "Ecuador",
        "Chile",
        "Peruvian Basin",
        "Near the coast of Ecuador",
        "",
        None,
        123,
    ],
)
def test_rechaza_lugares_que_no_son_de_peru(lugar):
    assert not es_lugar_peru(lugar)
