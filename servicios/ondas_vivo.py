# Visualización externa de estaciones Raspberry Shake en Perú

from flask import Blueprint, render_template

ESTACIONES_VISOR = [
    {"codigo": "R7D84", "region": "Junín"},
    {"codigo": "R706F", "region": "Cusco"},
    {"codigo": "RCF56", "region": "Huánuco"},
    {"codigo": "RD3F4", "region": "Huánuco"},
    {"codigo": "S2768", "region": "Lambayeque"},
    {"codigo": "R09DF", "region": "Lima Metropolitana"},
    {"codigo": "R63B6", "region": "Lima Metropolitana"},
    {"codigo": "R7282", "region": "Lima Metropolitana"},
    {"codigo": "RB938", "region": "Lima Metropolitana"},
    {"codigo": "RCD8F", "region": "Lima Metropolitana"},
    {"codigo": "S7141", "region": "Lima Metropolitana"},
]


def crear_blueprint_ondas():
    bp = Blueprint("ondas", __name__)

    @bp.get("/ondas-en-vivo")
    def pagina():
        return render_template(
            "ondas_vivo.html",
            estaciones=ESTACIONES_VISOR,
            regiones=sorted({e["region"] for e in ESTACIONES_VISOR}),
        )

    return bp
