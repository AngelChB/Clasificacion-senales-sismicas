# Aplicación web y rutas de consulta

import csv
import os
import threading
import json
import time
from datetime import datetime, timedelta, timezone
from flask import Flask, render_template, request, redirect, url_for, jsonify
from werkzeug.utils import secure_filename
from servicios.monitor_multiestacion import MonitorMultiEstacion

app = Flask(__name__)

_monitor_iniciado = False

_monitor_lock = threading.Lock()

_monitor_multi = None

# Inicio del monitor en segundo plano


def _iniciar_monitor():
    global _monitor_iniciado, _monitor_multi
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        return
    with _monitor_lock:
        if _monitor_iniciado:
            return
        _monitor_iniciado = True
        _monitor_multi = MonitorMultiEstacion()
        hilo = threading.Thread(target=_monitor_multi.ejecutar, daemon=True)
        hilo.start()


def _obtener_monitor_multi():
    return _monitor_multi


_tarea_diaria_iniciado = False

_tarea_diaria_lock = threading.Lock()

# Programación de la actualización diaria


def _segundos_hasta_0010():
    ahora = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=-5)))
    proximo = ahora.replace(hour=0, minute=10, second=0, microsecond=0)
    if proximo <= ahora:
        proximo += timedelta(days=1)
    return (proximo - ahora).total_seconds()


def _bucle_tarea_diaria():
    from servicios.actualizacion_pronostico import (
        estado_actualizacion,
        solicitar_actualizacion,
    )

    if not estado_actualizacion().get("datos_al_dia"):
        solicitar_actualizacion()
    while True:
        time.sleep(_segundos_hasta_0010())
        solicitar_actualizacion()


def _iniciar_tarea_diaria():
    global _tarea_diaria_iniciado
    with _tarea_diaria_lock:
        if _tarea_diaria_iniciado:
            return
        _tarea_diaria_iniciado = True
        threading.Thread(
            target=_bucle_tarea_diaria, daemon=True, name="actualizacion-igp-diaria"
        ).start()


UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")

ALLOWED_EXTENSIONS = {"txt", "npy"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

RUTA_HISTORIAL_MULTI = os.path.join(BASE_DIR, "data", "historial_detector_multi.csv")

RUTA_RESULTADOS_ESTACION_MULTI = os.path.join(
    BASE_DIR, "data", "resultados_estacion_multi.csv"
)

RUTA_PRONOSTICO_MARKOV = os.path.join(BASE_DIR, "data", "pronostico_markov.json")

# Validación de archivos y lectura de historiales


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def _bool_o_none(valor):
    if valor is None:
        return None
    texto = str(valor).strip().lower()
    if texto in ("true", "1", "si", "sí", "yes"):
        return True
    if texto in ("false", "0", "no"):
        return False
    return None


def _texto_o_none(valor):
    if valor is None:
        return None
    texto = str(valor).strip()
    if texto == "":
        return None
    return texto


def _flotante_o_none(valor):
    if valor is None:
        return None
    texto = str(valor).strip()
    if texto == "":
        return None
    try:
        return float(texto)
    except (TypeError, ValueError):
        return None


def _entero_o_none(valor):
    if valor is None:
        return None
    texto = str(valor).strip()
    if texto == "":
        return None
    try:
        return int(texto)
    except (TypeError, ValueError):
        return None


def _leer_csv(ruta):
    if not os.path.exists(ruta):
        return []
    filas = []
    try:
        with open(ruta, "r", encoding="utf-8", newline="") as archivo:
            reader = csv.DictReader(archivo)
            for fila in reader:
                filas.append(fila)
    except Exception:
        return []
    return filas


@app.context_processor
def configuracion_red_para_paginas():
    from servicios.multiestacion import ESTACIONES

    return {
        "estaciones_red": list(ESTACIONES),
        "nombres_estaciones": {
            codigo: f"{config.get('nombre', codigo)} · {config.get('pais', '')}".rstrip(
                " ·"
            )
            for codigo, config in ESTACIONES.items()
        },
    }


@app.route("/")
def index():
    _iniciar_monitor()
    _iniciar_tarea_diaria()
    return render_template("index.html")


@app.route("/mapa-pronostico")
def mapa_pronostico():
    return render_template("mapa_pronostico.html")


@app.route("/api/estado-multiestacion")
def api_estado_multiestacion():
    monitor = _obtener_monitor_multi()
    if monitor is None:
        return jsonify({"available": False, "estaciones": {}})
    try:
        snapshot = monitor.obtener_estado_multiestacion()
        return jsonify(
            {
                "available": True,
                "total_estaciones": snapshot["total_estaciones"],
                "estaciones": snapshot["estaciones"],
            }
        )
    except Exception as e:
        return jsonify({"available": False, "estaciones": {}, "error": str(e)})


@app.route("/api/historial-multiestacion")
def api_historial_multiestacion():
    filas = _leer_csv(RUTA_HISTORIAL_MULTI)
    if not filas:
        return jsonify({"available": False, "historial": []})
    historial = []
    for fila in filas:
        historial.append(
            {
                "fecha_utc": fila.get("fecha_utc") or "",
                "id_estacion": fila.get("id_estacion") or "",
                "prob_sismo": _flotante_o_none(fila.get("prob_sismo")),
                "prob_ruido": _flotante_o_none(fila.get("prob_ruido")),
                "clasificacion": fila.get("clasificacion") or "",
                "consecutivas": _entero_o_none(fila.get("consecutivas")),
                "evento_activo": _bool_o_none(fila.get("evento_activo")),
                "eventos_confirmados": _entero_o_none(fila.get("eventos_confirmados")),
            }
        )
    historial = historial[-50:]
    historial.reverse()
    return jsonify({"available": True, "historial": historial})


@app.route("/api/ultimo-evento-multiestacion")
def api_ultimo_evento_multiestacion():
    filas = _leer_csv(RUTA_RESULTADOS_ESTACION_MULTI)
    if not filas:
        return jsonify({"available": False})
    fila = filas[-1]
    return jsonify(
        {
            "available": True,
            "id_registro": _entero_o_none(fila.get("id_registro")),
            "id_estacion": _texto_o_none(fila.get("id_estacion")),
            "tiempo_confirmacion": _texto_o_none(fila.get("tiempo_confirmacion")),
            "inicio_utc": _texto_o_none(fila.get("inicio_utc")),
            "fin_utc": _texto_o_none(fila.get("fin_utc")),
            "picker": {
                "status": _texto_o_none(fila.get("picker_status")),
                "valido": _bool_o_none(fila.get("picker_valido")),
                "p_segundos": _flotante_o_none(fila.get("p_segundos")),
                "s_segundos": _flotante_o_none(fila.get("s_segundos")),
                "sp_segundos": _flotante_o_none(fila.get("sp_segundos")),
                "tiempo_p_utc": _texto_o_none(fila.get("tiempo_p_utc")),
                "tiempo_s_utc": _texto_o_none(fila.get("tiempo_s_utc")),
                "prob_p": _flotante_o_none(fila.get("prob_p")),
                "prob_s": _flotante_o_none(fila.get("prob_s")),
            },
        }
    )


@app.route("/api/pronostico-markov/actualizar", methods=["POST"])
def actualizar_pronostico_post():
    from servicios.actualizacion_pronostico import solicitar_actualizacion

    iniciado = solicitar_actualizacion()
    return (jsonify({"iniciado": iniciado}), 202 if iniciado else 409)


@app.route("/api/pronostico-markov")
def api_pronostico_markov():
    from servicios.actualizacion_pronostico import estado_actualizacion

    try:
        if not os.path.exists(RUTA_PRONOSTICO_MARKOV):
            return jsonify(
                {"available": False, "error": "No existe pronostico_markov.json"}
            )
        with open(RUTA_PRONOSTICO_MARKOV, "r", encoding="utf-8") as archivo:
            datos = json.load(archivo)
        return jsonify(
            {"available": True, "datos": datos, "actualizacion": estado_actualizacion()}
        )
    except Exception as e:
        return (jsonify({"available": False, "error": str(e)}), 500)


@app.route("/analizar", methods=["GET"])
def analizar_get():
    return render_template("analizar.html")


@app.route("/analizar", methods=["POST"])
def analizar_post():
    if "archivo" not in request.files:
        return redirect(url_for("analizar_get"))
    file = request.files["archivo"]
    if file.filename == "":
        return redirect(url_for("analizar_get"))
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
        file.save(filepath)
        from servicios.detector import procesar

        resultado = procesar(filepath)
        return render_template("resultado.html", archivo=filename, resultado=resultado)
    return redirect(url_for("analizar_get"))


from servicios.demo_historica import crear_blueprint_demo

app.register_blueprint(crear_blueprint_demo())

from servicios.ondas_vivo import crear_blueprint_ondas

app.register_blueprint(crear_blueprint_ondas())

# Inicio del servidor

if __name__ == "__main__":
    _iniciar_tarea_diaria()
    app.run(debug=False, use_reloader=False)
