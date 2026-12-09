# Actualización del catálogo IGP y del pronóstico

from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import math
import threading
import time
import unicodedata
from zoneinfo import ZoneInfo
import pandas as pd
import requests

BASE = Path(__file__).resolve().parents[1]

DATA = BASE / "data"

URL_IGP = "https://ide.igp.gob.pe/arcgis/rest/services/monitoreocensis/SismosReportados/MapServer/0/query"

CACHE = DATA / "catalogo_igp_actualizacion.json"

ESTADO = DATA / "estado_actualizacion_pronostico.json"

_trabajo = threading.Lock()

_estado_lock = threading.Lock()

_ejecutando = False

DEPARTAMENTOS = set(
    "AMAZONAS|ANCASH|APURIMAC|AREQUIPA|AYACUCHO|CAJAMARCA|CALLAO|CUSCO|CUZCO|HUANCAVELICA|HUANUCO|ICA|JUNIN|LA LIBERTAD|LAMBAYEQUE|LIMA|LORETO|MADRE DE DIOS|MOQUEGUA|PASCO|PIURA|PUNO|SAN MARTIN|TACNA|TUMBES|UCAYALI".split(
        "|"
    )
)


def _escribir(path, objeto):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(
        json.dumps(objeto, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    for intento in range(20):
        try:
            temp.replace(path)
            return
        except PermissionError:
            if intento == 19:
                raise
            time.sleep(0.05)


def _leer(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def normalizar_evento(a):
    departamento = "".join(
        (
            c
            for c in unicodedata.normalize(
                "NFKD", str(a.get("departamento") or "").upper().strip()
            )
            if not unicodedata.combining(c)
        )
    )
    referencia = "".join(
        (
            c
            for c in unicodedata.normalize(
                "NFKD", str(a.get("ref") or "").upper().strip()
            )
            if not unicodedata.combining(c)
        )
    )
    costa_peru = (
        departamento == "OCEANO"
        and referencia.rsplit(" - ", 1)[-1].strip() in DEPARTAMENTOS
    )
    if departamento not in DEPARTAMENTOS and (not costa_peru):
        return None
    fecha = datetime.fromtimestamp(float(a["fechaevento"]) / 1000, timezone.utc)
    lat, lon, mag = (float(a["lat"]), float(a["lon"]), float(a["magnitud"]))
    if not all((math.isfinite(v) for v in (lat, lon, mag))) or not (
        -90 <= lat <= 90 and -180 <= lon <= 180 and (-2 <= mag <= 10)
    ):
        raise ValueError("IGP devolvió parámetros numéricos no válidos.")
    identificador = a.get("code")
    if not identificador:
        raise ValueError("IGP devolvió un evento sin identificador estable.")
    return dict(
        id=str(identificador),
        origen_utc=fecha.isoformat(),
        latitud=lat,
        longitud=lon,
        magnitud=mag,
        departamento=departamento,
        referencia=a.get("ref", ""),
    )


# Consulta del catálogo sísmico


def descargar_eventos(desde, hasta, sesion=None):
    get = (sesion or requests).get
    if desde.utcoffset() is None or hasta.utcoffset() is None or desde >= hasta:
        raise ValueError(
            "La consulta requiere límites con zona horaria y un intervalo positivo."
        )
    respuesta = get(URL_IGP.rsplit("/query", 1)[0], params={"f": "json"}, timeout=35)
    respuesta.raise_for_status()
    capa = respuesta.json()
    if capa.get("error") or capa.get("datesInUnknownTimezone"):
        raise RuntimeError(
            "No se pudo determinar la zona horaria de las fechas del IGP."
        )
    referencia = capa.get("dateFieldsTimeReference") or {}
    nombre_zona = referencia.get("timeZoneIANA")
    if nombre_zona:
        zona_consulta = ZoneInfo(nombre_zona)
    elif referencia.get("timeZone") == "SA Pacific Standard Time":
        zona_consulta = timezone(timedelta(hours=-5))
    elif not referencia or referencia.get("timeZone") == "UTC":
        zona_consulta = timezone.utc
    else:
        raise RuntimeError("La zona horaria del catálogo IGP no está soportada.")
    desde_local = desde.astimezone(zona_consulta)
    hasta_local = hasta.astimezone(zona_consulta)
    where = f"fechaevento >= TIMESTAMP '{desde_local:%Y-%m-%d %H:%M:%S}' AND fechaevento < TIMESTAMP '{hasta_local:%Y-%m-%d %H:%M:%S}'"

    def consulta(**extra):
        r = get(URL_IGP, params=dict(where=where, f="json", **extra), timeout=35)
        r.raise_for_status()
        obj = r.json()
        if obj.get("error"):
            raise RuntimeError("La consulta al catálogo IGP devolvió un error.")
        return obj

    total = consulta(returnCountOnly="true").get("count")
    if not isinstance(total, int) or total < 0:
        raise RuntimeError("No se pudo verificar la cantidad de eventos del IGP.")
    bruto = []
    while len(bruto) < total:
        obj = consulta(
            outFields="objectid,code,fechaevento,lat,lon,magnitud,ref,departamento",
            returnGeometry="false",
            orderByFields="fechaevento ASC,objectid ASC",
            resultOffset=len(bruto),
            resultRecordCount=1000,
        )
        pagina = obj.get("features", [])
        if not pagina:
            raise RuntimeError("La descarga del catálogo quedó incompleta.")
        bruto.extend(pagina)
    if len(bruto) != total:
        raise RuntimeError(
            "El catálogo cambió durante la descarga. Vuelve a actualizar."
        )
    eventos = []
    for feature in bruto:
        e = normalizar_evento(feature["attributes"])
        if e is not None:
            if not desde <= datetime.fromisoformat(e["origen_utc"]) < hasta:
                raise ValueError("IGP devolvió un evento fuera del periodo solicitado.")
            eventos.append(e)
    if len({e["id"] for e in eventos}) != len(eventos):
        raise RuntimeError("El catálogo contiene identificadores duplicados.")
    return (eventos, len(bruto) - len(eventos))


# Sincronización del catálogo y cálculo de Markov


def sincronizar_y_calcular():
    base = pd.read_excel(DATA / "catalogo_sismos_peru.xlsx")
    base["fecha UTC"] = pd.to_datetime(base["fecha UTC"], errors="raise").dt.normalize()
    columnas = ["fecha UTC", "latitud (º)", "longitud (º)", "magnitud (M)"]
    if base[columnas].isna().any().any():
        raise ValueError("El catálogo histórico contiene valores faltantes requeridos.")
    ahora = datetime.now(timezone.utc)
    corte = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
    anterior = _leer(CACHE)
    if anterior.get("version") != 3:
        anterior = {}
    inicio = (
        datetime.fromisoformat(anterior["cobertura_desde_utc"])
        if anterior
        else base["fecha UTC"].max().to_pydatetime().replace(tzinfo=timezone.utc)
        - timedelta(days=7)
    )
    if inicio.year <= 2025:
        raise ValueError(
            "El tramo de actualización invadiría los años históricos reservados."
        )
    desde = (
        max(
            inicio,
            datetime.fromisoformat(anterior["cobertura_hasta_utc"]) - timedelta(days=7),
        )
        if anterior
        else inicio
    )
    nuevos, excluidos = descargar_eventos(desde, corte)
    conservados = [
        e
        for e in anterior.get("eventos", [])
        if datetime.fromisoformat(e["origen_utc"]) < desde
    ]
    eventos = sorted(
        {e["id"]: e for e in conservados + nuevos}.values(),
        key=lambda e: e["origen_utc"],
    )
    registros = [
        {
            "fecha UTC": pd.Timestamp(e["origen_utc"]).tz_convert(None).normalize(),
            "latitud (º)": e["latitud"],
            "longitud (º)": e["longitud"],
            "magnitud (M)": e["magnitud"],
        }
        for e in eventos
    ]
    reciente = pd.DataFrame(registros, columns=columnas)
    historico = base.loc[
        base["fecha UTC"] < pd.Timestamp(inicio).tz_convert(None), columnas
    ]
    completo = pd.concat([historico, reciente], ignore_index=True)
    if completo.empty:
        raise ValueError("No hay datos suficientes para el pronóstico.")
    cache = dict(
        version=3,
        fuente="IGP/CENSIS",
        cobertura_desde_utc=inicio.isoformat(),
        cobertura_hasta_utc=corte.isoformat(),
        consultado_utc=ahora.isoformat(),
        eventos=eventos,
    )
    _escribir(CACHE, cache)
    dia_base = corte - timedelta(days=1)
    metadata = dict(
        fuente_actualizacion="IGP/CENSIS",
        actualizado_utc=datetime.now(timezone.utc).isoformat(),
        cobertura_hasta_utc=corte.isoformat(),
        fecha_base_utc=dia_base.date().isoformat(),
        fecha_pronostico_1_dia_utc=corte.date().isoformat(),
        fecha_pronostico_7_dias_utc=(dia_base + timedelta(days=7)).date().isoformat(),
        eventos_recientes=len(eventos),
        excluidos_fuera_ambito=excluidos,
        ultimo_evento_igp_utc=eventos[-1]["origen_utc"] if eventos else None,
        nota_actualizacion="Se usan días completos UTC. Los registros del IGP pueden revisarse; ausencia de reportes no garantiza ausencia de sismos.",
    )
    from servicios.markov_peru import actualizar_pronostico_markov

    resultado = actualizar_pronostico_markov(
        datos=completo, fecha_corte=dia_base.date().isoformat(), metadata=metadata
    )
    return metadata


def estado_actualizacion():
    obj = _leer(ESTADO)
    with _estado_lock:
        obj["ejecutando"] = _ejecutando
    forecast = _leer(DATA / "pronostico_markov.json")
    obj["cobertura_hasta_utc"] = forecast.get("cobertura_hasta_utc")
    obj["actualizado_utc"] = forecast.get("actualizado_utc")
    corte = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    try:
        obj["datos_al_dia"] = (
            datetime.fromisoformat(forecast["cobertura_hasta_utc"]) >= corte
        )
    except (KeyError, ValueError):
        obj["datos_al_dia"] = False
    return obj


def solicitar_actualizacion():
    global _ejecutando
    if not _trabajo.acquire(blocking=False):
        return False
    with _estado_lock:
        _ejecutando = True

    def ejecutar():
        global _ejecutando
        try:
            _escribir(
                ESTADO,
                dict(
                    estado="actualizando",
                    mensaje="Consultando el catálogo del IGP y recalculando…",
                ),
            )
            meta = sincronizar_y_calcular()
            _escribir(
                ESTADO,
                dict(
                    estado="completado",
                    mensaje="Datos del IGP sincronizados y pronóstico recalculado.",
                    **meta,
                ),
            )
        except Exception as exc:
            print("[Pronostico] Error de actualización:", repr(exc), flush=True)
            _escribir(
                ESTADO,
                dict(
                    estado="error",
                    mensaje="No se pudo actualizar. Se conserva el último pronóstico válido.",
                    detalle=str(exc),
                    intento_utc=datetime.now(timezone.utc).isoformat(),
                ),
            )
        finally:
            with _estado_lock:
                _ejecutando = False
            _trabajo.release()

    try:
        threading.Thread(
            target=ejecutar, daemon=True, name="actualizacion-pronostico"
        ).start()
    except Exception:
        with _estado_lock:
            _ejecutando = False
        _trabajo.release()
        raise
    return True
