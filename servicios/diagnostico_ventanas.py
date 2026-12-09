# Registro y consulta de ventanas procesadas

import json
import os
import queue
import tempfile
import threading
import time
import numpy as np

CARPETA_DIAGNOSTICO = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "data", "diagnostico_ventanas"
)

DIAG_MAX_MB = 500.0

DIAG_COLA_MAXIMA = 32

DIAG_ACTIVADO = True

FRECUENCIA_MUESTREO_DEFAULT = 100.0

SHAPE_ESPERADO = (6000, 3)

TIPOS_VENTANA = ("confirmacion", "picker")

DIAG_CONTEXTO_SEGUNDOS = 120.0

DIAG_RETENCION_EDAD_MIN_S = 60.0

TAMANO_MB = 1024 * 1024

_cola = queue.Queue(maxsize=DIAG_COLA_MAXIMA)

_hilo = None

_cerrojo_hilo = threading.Lock()

_descartados = 0


def _carpeta_activa():
    return os.environ.get("SISMIC_DIAG_CARPETA", CARPETA_DIAGNOSTICO)


def _a_str(valor):
    if valor is None:
        return None
    return str(valor)


def _serializar(obj):
    return str(obj)


def _iniciar_hilo():
    global _hilo
    with _cerrojo_hilo:
        if _hilo is not None and _hilo.is_alive():
            return _hilo
        hilo = threading.Thread(
            target=_hilo_escritor, name="diag-ventanas", daemon=True
        )
        hilo.start()
        _hilo = hilo
        return _hilo


def _hilo_escritor():
    while True:
        pendiente = _cola.get()
        try:
            clase = pendiente.get("clase", "ventana")
            if clase == "contexto":
                escrito = _escribir_contexto(pendiente)
            else:
                escrito = _escribir_pendiente(pendiente)
            if escrito:
                _aplicar_retencion()
        except Exception as e:
            print(f"[DIAG] error escribiendo diagnostico: {e}")
        finally:
            _cola.task_done()


def _escribir_pendiente(pendiente):
    evento_id = pendiente.get("evento_id")
    tipo = pendiente.get("tipo")
    nombre_base = f"{evento_id}__{tipo}"
    carpeta = _carpeta_activa()
    ruta_npy = os.path.join(carpeta, f"{nombre_base}.npy")
    ruta_json = os.path.join(carpeta, f"{nombre_base}.json")
    if os.path.exists(ruta_npy) or os.path.exists(ruta_json):
        print(f"[DIAG] ya existe, no sobrescribe: {nombre_base}")
        return False
    X = np.asarray(pendiente.get("X"), dtype=np.float32)
    if X.shape != SHAPE_ESPERADO:
        print(f"[DIAG] shape inesperado ({X.shape}), omitido")
        return False
    os.makedirs(carpeta, exist_ok=True)
    fd, tmp_npy = tempfile.mkstemp(dir=carpeta, suffix=".tmp.npy")
    os.close(fd)
    try:
        np.save(tmp_npy, X, allow_pickle=False)
        os.replace(tmp_npy, ruta_npy)
    except Exception:
        if os.path.exists(tmp_npy):
            os.remove(tmp_npy)
        raise
    metadata = {
        "version_diagnostico": 1,
        "evento_id": evento_id,
        "tipo_ventana": tipo,
        "estacion": pendiente.get("estacion"),
        "inicio_utc": _a_str(pendiente.get("inicio_utc")),
        "fin_utc": _a_str(pendiente.get("fin_utc")),
        "frecuencia_hz": float(pendiente.get("fs_hz", FRECUENCIA_MUESTREO_DEFAULT)),
        "canales": list(pendiente.get("canales") or []),
        "n_muestras": int(X.shape[0]),
        "shape": list(X.shape),
        "resultados": pendiente.get("resultados") or {},
        "extra": pendiente.get("extra") or {},
    }
    fd, tmp_json = tempfile.mkstemp(dir=carpeta, suffix=".json.tmp")
    os.close(fd)
    try:
        with open(tmp_json, "w", encoding="utf-8") as archivo:
            json.dump(
                metadata, archivo, ensure_ascii=False, indent=2, default=_serializar
            )
        os.replace(tmp_json, ruta_json)
    except Exception:
        if os.path.exists(tmp_json):
            os.remove(tmp_json)
        raise
    print(f"[DIAG] {tipo} guardado: {nombre_base}")
    return True


def _escribir_contexto(pendiente):
    evento_id = pendiente.get("evento_id")
    contexto = pendiente.get("contexto")
    if contexto is None:
        print("[DIAG] contexto None, omitido")
        return False
    nombre_base = f"{evento_id}__contexto"
    carpeta = _carpeta_activa()
    ruta_npz = os.path.join(carpeta, f"{nombre_base}.npz")
    ruta_json = os.path.join(carpeta, f"{nombre_base}.json")
    if os.path.exists(ruta_npz) or os.path.exists(ruta_json):
        print(f"[DIAG] ya existe, no sobrescribe: {nombre_base}")
        return False
    segmentos = contexto.get("segmentos") or {}
    canales = list(pendiente.get("canales") or segmentos.keys())
    for canal in segmentos.keys():
        if canal not in canales:
            canales.append(canal)
    os.makedirs(carpeta, exist_ok=True)
    arrays = {}
    canales_data = []
    for i, canal in enumerate(canales):
        segs = segmentos.get(canal) or []
        partes = []
        offsets = []
        n_muestras = []
        fss = []
        offset = 0
        meta_segs = []
        for seg in segs:
            datos = np.asarray(seg.get("datos"))
            if datos.ndim != 1:
                datos = datos.reshape(-1)
            n = int(datos.size)
            fs_seg = float(seg.get("frecuencia_hz", FRECUENCIA_MUESTREO_DEFAULT))
            offsets.append(offset)
            n_muestras.append(n)
            fss.append(fs_seg)
            partes.append(datos)
            offset += n
            meta_segs.append(
                {
                    "inicio_utc": _a_str(seg.get("inicio_utc")),
                    "fin_utc": _a_str(seg.get("fin_utc")),
                    "frecuencia_hz": fs_seg,
                    "n_muestras": n,
                }
            )
        if partes:
            datos_canal = np.concatenate(partes)
        else:
            datos_canal = np.zeros(0, dtype=np.float32)
        arrays[f"datos_{i}"] = datos_canal
        arrays[f"offsets_{i}"] = np.asarray(offsets, dtype=np.int64)
        arrays[f"n_muestras_{i}"] = np.asarray(n_muestras, dtype=np.int64)
        arrays[f"fs_{i}"] = np.asarray(fss, dtype=np.float64)
        canales_data.append({"canal": canal, "segmentos": meta_segs})
    fd, tmp_npz = tempfile.mkstemp(dir=carpeta, suffix=".tmp.npz")
    os.close(fd)
    try:
        np.savez_compressed(tmp_npz, **arrays)
        os.replace(tmp_npz, ruta_npz)
    except Exception:
        if os.path.exists(tmp_npz):
            os.remove(tmp_npz)
        raise
    huecos = contexto.get("huecos") or []
    metadata = {
        "version_diagnostico": 2,
        "evento_id": evento_id,
        "tipo_ventana": "contexto",
        "estacion": pendiente.get("estacion"),
        "canales": canales,
        "segundos_solicitados": contexto.get("segundos_solicitados"),
        "inicio_utc": _a_str(contexto.get("inicio_utc")),
        "fin_utc": _a_str(contexto.get("fin_utc")),
        "frecuencia_hz": "variable por segmento",
        "segmentos": canales_data,
        "n_segmentos_total": sum((len(c["segmentos"]) for c in canales_data)),
        "huecos": [
            {
                "canal": h.get("canal"),
                "desde_utc": _a_str(h.get("desde_utc")),
                "hasta_utc": _a_str(h.get("hasta_utc")),
                "duracion_s": h.get("duracion_s"),
                "frecuencia_hz": h.get("frecuencia_hz"),
                "muestras_faltantes": h.get("muestras_faltantes"),
            }
            for h in huecos
        ],
        "n_huecos": len(huecos),
        "resultados": pendiente.get("resultados") or {},
        "extra": pendiente.get("extra") or {},
    }
    fd, tmp_json = tempfile.mkstemp(dir=carpeta, suffix=".json.tmp")
    os.close(fd)
    try:
        with open(tmp_json, "w", encoding="utf-8") as archivo:
            json.dump(
                metadata, archivo, ensure_ascii=False, indent=2, default=_serializar
            )
        os.replace(tmp_json, ruta_json)
    except Exception:
        if os.path.exists(tmp_json):
            os.remove(tmp_json)
        raise
    print(f"[DIAG] contexto guardado: {nombre_base}")
    return True


# Registro de ventanas y contexto


def guardar_ventana(
    evento_id,
    tipo,
    X,
    inicio_utc,
    fin_utc,
    estacion,
    canales=None,
    fs_hz=FRECUENCIA_MUESTREO_DEFAULT,
    resultados=None,
    extra=None,
):
    global _descartados
    if not DIAG_ACTIVADO:
        return False
    if tipo not in TIPOS_VENTANA:
        print(f"[DIAG] tipo invalido: {tipo}")
        return False
    if not evento_id:
        print("[DIAG] evento_id vacio, guardado omitido")
        return False
    if X is None:
        print("[DIAG] senal X None, guardado omitido")
        return False
    _iniciar_hilo()
    try:
        _cola.put(
            {
                "clase": "ventana",
                "evento_id": evento_id,
                "tipo": tipo,
                "X": X,
                "inicio_utc": inicio_utc,
                "fin_utc": fin_utc,
                "estacion": estacion,
                "canales": canales or [],
                "fs_hz": fs_hz,
                "resultados": resultados or {},
                "extra": extra or {},
            },
            timeout=0,
        )
        return True
    except queue.Full:
        _descartados += 1
        if _descartados % 10 == 1:
            print(
                f"[DIAG] cola llena, descartados {_descartados} (monitoreo no se bloquea)"
            )
        return False


def guardar_contexto(
    evento_id, contexto, estacion, canales=None, resultados=None, extra=None
):
    global _descartados
    if not DIAG_ACTIVADO:
        return False
    if not evento_id:
        print("[DIAG] evento_id vacio, guardado omitido")
        return False
    if contexto is None:
        print("[DIAG] contexto None, guardado omitido")
        return False
    _iniciar_hilo()
    try:
        _cola.put(
            {
                "clase": "contexto",
                "evento_id": evento_id,
                "contexto": contexto,
                "estacion": estacion,
                "canales": canales or [],
                "resultados": resultados or {},
                "extra": extra or {},
            },
            timeout=0,
        )
        return True
    except queue.Full:
        _descartados += 1
        if _descartados % 10 == 1:
            print(
                f"[DIAG] cola llena, descartados {_descartados} (monitoreo no se bloquea)"
            )
        return False


def _tamano_carpeta(carpeta):
    total = 0
    if not os.path.isdir(carpeta):
        return 0
    try:
        with os.scandir(carpeta) as entradas:
            for entrada in entradas:
                if entrada.is_file():
                    try:
                        total += os.path.getsize(entrada.path)
                    except OSError:
                        pass
    except OSError:
        pass
    return total


def _listar_archivos(carpeta):
    archivos = []
    try:
        with os.scandir(carpeta) as entradas:
            for entrada in entradas:
                if not entrada.is_file():
                    continue
                try:
                    archivos.append(
                        (
                            entrada.path,
                            os.path.getmtime(entrada.path),
                            os.path.getsize(entrada.path),
                        )
                    )
                except OSError:
                    pass
    except OSError:
        pass
    return archivos


def _agrupar_por_evento(archivos):
    grupos = {}
    sueltos = []
    for ruta, mtime, tamano in archivos:
        nombre = os.path.basename(ruta)
        if "__" in nombre:
            evento_id = nombre.split("__", 1)[0]
            grupos.setdefault(evento_id, []).append((ruta, mtime, tamano))
        else:
            sueltos.append((ruta, mtime, tamano))
    return (grupos, sueltos)


def _aplicar_retencion():
    carpeta = _carpeta_activa()
    limite = float(DIAG_MAX_MB) * TAMANO_MB
    if not os.path.isdir(carpeta):
        return 0
    total = _tamano_carpeta(carpeta)
    if total <= limite:
        return 0
    archivos = _listar_archivos(carpeta)
    grupos, sueltos = _agrupar_por_evento(archivos)
    ahora = time.time()
    unidades = []
    for evento_id, lista in grupos.items():
        mtime_nuevo = max((item[1] for item in lista))
        tamano = sum((item[2] for item in lista))
        unidades.append((mtime_nuevo, tamano, [item[0] for item in lista]))
    for ruta, mtime, tamano in sueltos:
        unidades.append((mtime, tamano, [ruta]))
    unidades.sort(key=lambda u: u[0])
    borrados = 0
    pendientes = 0
    for mtime_nuevo, tamano, rutas in unidades:
        if total <= limite:
            break
        if ahora - mtime_nuevo < DIAG_RETENCION_EDAD_MIN_S:
            pendientes += 1
            continue
        for ruta in rutas:
            try:
                tamano_ruta = os.path.getsize(ruta)
                os.remove(ruta)
                total -= tamano_ruta
                borrados += 1
            except OSError:
                pass
    if borrados:
        print(
            f"[DIAG] retencion: borrados {borrados} archivos (eventos completos, limite {DIAG_MAX_MB:.0f} MB)"
        )
    if pendientes and total > limite:
        print(
            f"[DIAG] retencion: {pendientes} evento(s) reciente(s) conservado(s) (aun en escritura)"
        )
    return borrados
