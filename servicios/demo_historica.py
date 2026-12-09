# Demostración con registros sísmicos históricos

import csv
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import uuid
from servicios.ambito_peru import es_lugar_peru

BASE = Path(__file__).resolve().parents[1]

CACHE = BASE / "data" / "cache_validacion_historica"

CARPETA = BASE / "data" / "demostraciones"


def eventos_disponibles():
    archivo = BASE / "data" / "validacion_historica_detector_eventos.csv"
    if not archivo.exists():
        return []
    try:
        verificados = json.loads(
            (BASE / "data/eventos_pais_verificado.json").read_text(encoding="utf-8")
        )["eventos"]
    except (OSError, ValueError, KeyError):
        return []
    with archivo.open(encoding="utf-8-sig", newline="") as f:
        eventos = []
        for r in csv.DictReader(f):
            referencia = verificados.get(r["event_id"], {})
            if not es_lugar_peru(referencia.get("lugar")):
                continue
            if not any(CACHE.glob(r["event_id"] + "__*.npz")):
                continue
            eventos.append(
                dict(
                    r,
                    lugar=referencia["lugar"],
                    pais="Perú",
                    url_catalogo=referencia.get("url"),
                )
            )
    return sorted(
        eventos,
        key=lambda e: (
            -int(e.get("estaciones_detectaron") or 0),
            -float(e.get("magnitud") or 0),
        ),
    )


def escribir(path, contenido):
    temporal = path.with_suffix(".tmp")
    temporal.write_text(
        json.dumps(contenido, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    for intento in range(20):
        try:
            os.replace(temporal, path)
            break
        except PermissionError:
            if intento == 19:
                raise
            time.sleep(0.05)


# Rutas de la demostración histórica


def crear_blueprint_demo():
    from flask import Blueprint, jsonify, render_template, request

    bp = Blueprint("demo", __name__)
    lock = threading.Lock()
    trabajo = {}

    @bp.get("/demostracion", endpoint="pagina")
    def pagina():
        return render_template("demostracion.html", eventos=eventos_disponibles())

    @bp.post("/api/demostracion")
    def iniciar():
        datos = request.get_json(silent=True) or {}
        if not isinstance(datos, dict):
            return (jsonify(error="Solicitud inválida."), 400)
        identificador = datos.get("evento")
        if identificador not in {e["event_id"] for e in eventos_disponibles()}:
            return (
                jsonify(
                    error="Solo se admiten sismos verificados de Perú con señales históricas disponibles."
                ),
                400,
            )
        with lock:
            if trabajo and trabajo["proceso"].poll() is None:
                return (jsonify(error="Ya hay una demostración en ejecución."), 409)
            CARPETA.mkdir(exist_ok=True)
            salida = CARPETA / (uuid.uuid4().hex + ".json")
            escribir(
                salida,
                dict(
                    estado="ejecutando", mensaje="Cargando los modelos…", estaciones=[]
                ),
            )
            entorno = dict(
                os.environ,
                PYTHONDONTWRITEBYTECODE="1",
                TF_NUM_INTRAOP_THREADS="1",
                TF_NUM_INTEROP_THREADS="1",
                OMP_NUM_THREADS="1",
            )
            with salida.with_suffix(".log").open("w", encoding="utf-8") as log:
                proceso = subprocess.Popen(
                    [
                        sys.executable,
                        "-u",
                        "-m",
                        "servicios.demo_historica",
                        identificador,
                        str(salida),
                    ],
                    cwd=BASE,
                    env=entorno,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            trabajo.update(proceso=proceso, salida=salida, inicio=time.monotonic())
        return (jsonify(estado="ejecutando"), 202)

    @bp.get("/api/demostracion")
    def estado():
        with lock:
            if not trabajo:
                return jsonify(estado="sin_iniciar")
            proceso = trabajo["proceso"]
            if proceso.poll() is None and time.monotonic() - trabajo["inicio"] > 300:
                proceso.kill()
                return jsonify(
                    estado="error",
                    mensaje="La demostración superó cinco minutos. Puedes intentarlo de nuevo.",
                )
            try:
                contenido = json.loads(trabajo["salida"].read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return jsonify(
                    estado="error",
                    mensaje="No se pudo leer el resultado de la demostración.",
                )
            if proceso.poll() is not None and contenido.get("estado") == "ejecutando":
                contenido.update(
                    estado="error",
                    mensaje="El proceso se interrumpió. Revisa el registro local de la demostración.",
                )
            return jsonify(contenido)

    return bp


INTERVALO_AVISOS_SEGUNDOS = 180


def agrupar_aviso(grupos, instante):
    if (
        not grupos
        or instante.timestamp - grupos[-1]["inicio_ts"] >= INTERVALO_AVISOS_SEGUNDOS
    ):
        grupos.append(dict(inicio_ts=instante.timestamp, confirmaciones_utc=[]))
    grupos[-1]["confirmaciones_utc"].append(str(instante))


# Reproducción y análisis del evento histórico


def ejecutar(identificador, salida):
    import numpy as np
    from obspy import UTCDateTime
    from servicios.multiestacion import ESTACIONES
    from servicios.detector_multiestacion import DetectorMultiEstacion
    from servicios.procesador_estacion import procesar_estacion
    from servicios.ventanas_historicas import construir_ventana, generar_ventanas

    evento = next((e for e in eventos_disponibles() if e["event_id"] == identificador))
    origen = UTCDateTime(evento["origin_time"])
    detector = DetectorMultiEstacion()
    resultado = dict(
        estado="ejecutando",
        evento=evento,
        estaciones=[],
        mensaje="Procesando señales históricas almacenadas.",
    )
    resultado["evento"] = {
        k: v for k, v in evento.items() if k not in ("latitud", "longitud")
    }
    for estacion, configuracion in ESTACIONES.items():
        fila = dict(
            estacion=estacion,
            estado="Sin datos históricos",
            confirmado=False,
            picker_valido=False,
            ventanas=0,
            max_prob=0,
            detalle="No hay una señal local utilizable para esta estación.",
            curva=[],
            grupos_avisos=[],
        )
        resultado["estaciones"].append(fila)
        resultado["mensaje"] = "Procesando " + estacion
        escribir(salida, resultado)
        archivo = CACHE / (identificador + "__" + estacion.replace(".", "_") + ".npz")
        if not archivo.exists():
            continue
        try:
            with np.load(archivo, allow_pickle=False) as z:
                meta = json.loads(str(z["meta"]))
                if meta.get("version") != 2 or float(meta["window_segundos"]) != 60:
                    raise ValueError("Versión del archivo histórico no compatible.")
                canales = {
                    c: (z["tiempos_" + c], z["datos_" + c])
                    for c in configuracion["canales"]
                    if "tiempos_" + c in z
                }
            if len(canales) != 3:
                continue
            fila.update(
                estado="Procesando ventanas",
                detalle="Evaluando el fragmento histórico.",
            )
            config = dict(meta, paso_segundos=5)
            pendiente = None
            procesado = False
            for ws, we in generar_ventanas(origen, config):
                x = construir_ventana(canales, configuracion["canales"], ws, we, 60)
                if x is None:
                    detector.estado[estacion]["consecutivas_sismo"] = 0
                    continue
                pred = detector.procesar_ventana(estacion, x, ws, we)
                if pred.get("status") != "ok":
                    raise ValueError(
                        pred.get("motivo", "No se pudo ejecutar el detector.")
                    )
                prob = float(pred.get("probabilidad_sismo") or 0)
                fila["ventanas"] += 1
                fila["max_prob"] = max(fila["max_prob"], prob)
                fila["curva"].append([round(float(we - origen), 2), round(prob, 5)])
                if pred.get("evento_nuevo"):
                    agrupar_aviso(fila["grupos_avisos"], we)
                if pred.get("evento_nuevo") and pendiente is None and (not procesado):
                    pendiente = we + 15
                    fila.update(
                        confirmado=True,
                        confirmacion_utc=str(we),
                        estado="Detección confirmada",
                    )
                if pendiente is not None and we >= pendiente and (not procesado):
                    obs = procesar_estacion(estacion, x, ws, we)
                    procesado = True
                    fila.update(
                        {
                            k: obs.get(k)
                            for k in (
                                "picker_valido",
                                "p_segundos",
                                "s_segundos",
                                "prob_p",
                                "prob_s",
                            )
                        }
                    )
                    fila["inicio_picker_utc"] = str(ws)
                    fila["detalle"] = obs.get("motivo") or (
                        "Llegadas P y S identificadas."
                        if fila["picker_valido"]
                        else "Llegadas P y S no válidas."
                    )
                    fila["senal"] = np.round(
                        ((x - x.mean(axis=0)) / np.maximum(x.std(axis=0), 1e-08))[::10],
                        4,
                    ).tolist()
                if fila["ventanas"] % 10 == 0:
                    escribir(salida, resultado)
            if not fila["ventanas"]:
                fila["detalle"] = (
                    "No hay una ventana continua de tres componentes con cobertura suficiente."
                )
            elif not fila["confirmado"]:
                fila.update(
                    estado="Sin confirmación 3/3",
                    detalle="No alcanzó tres ventanas positivas consecutivas.",
                )
            elif not procesado:
                fila["detalle"] = (
                    "El archivo termina antes de completar la espera de 15 s del picker."
                )
            else:
                fila["estado"] = (
                    "Llegadas P/S válidas"
                    if fila["picker_valido"]
                    else "Llegadas P/S no válidas"
                )
        except (ValueError, KeyError, OSError) as exc:
            fila.update(estado="Datos no utilizables", detalle=str(exc))
        escribir(salida, resultado)
    resultado.update(estado="completado", mensaje="Demostración terminada.")

    def convertir(obj):
        if isinstance(obj, dict):
            return {k: convertir(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [convertir(v) for v in obj]
        if isinstance(obj, UTCDateTime):
            return str(obj)
        if isinstance(obj, np.generic):
            return convertir(obj.item())
        if isinstance(obj, float) and (not math.isfinite(obj)):
            return None
        return obj

    escribir(salida, convertir(resultado))


# Ejecución del módulo

if __name__ == "__main__":
    salida = Path(sys.argv[2])
    try:
        ejecutar(sys.argv[1], salida)
    except Exception:
        import traceback

        traceback.print_exc()
        escribir(
            salida,
            dict(
                estado="error",
                mensaje="No se pudo completar la inferencia. Consulta el registro local de la demostración.",
            ),
        )
        raise
