# Recepción continua de señales sísmicas

import threading
import time
import numpy as np
from obspy import UTCDateTime
from obspy.clients.seedlink.easyseedlink import EasySeedLinkClient

SERVIDOR = "rtserve.earthscope.org:18000"

NETWORK = "II"

STATION = "NNA"

LOCATION = "00"

CANALES = ["BH1", "BH2", "BHZ"]

BUFFER_SEGUNDOS = 120

VENTANA_SEGUNDOS = 60

FRECUENCIA_TARGET = 100

MUESTRAS_TOTALES = VENTANA_SEGUNDOS * FRECUENCIA_TARGET

TIMEOUT_RED = 20

TOLERANCIA_FS = 1e-06

FACTOR_DUPLICADO = 0.5

FACTOR_GAP_MAXIMO = 1.5


def resumir_recepcion(canales, recepcion, ahora_mono=None, ahora_utc=None):
    ahora_mono = time.monotonic() if ahora_mono is None else ahora_mono
    ahora_utc = float(UTCDateTime().timestamp) if ahora_utc is None else ahora_utc
    faltantes = [c for c in canales if c not in recepcion]
    inactivos = [
        c
        for c in canales
        if c in recepcion and ahora_mono - recepcion[c]["monotonic"] > 45
    ]
    edades = [
        max(0.0, ahora_utc - recepcion[c]["fin_utc"]) for c in canales if c in recepcion
    ]
    retraso = max(edades) if edades else None
    reciente = bool(recepcion) and (not faltantes) and (not inactivos)
    if not recepcion:
        estado = "ESPERANDO DATOS"
    elif faltantes:
        estado = "CANALES INCOMPLETOS"
    elif inactivos:
        estado = "SIN RECEPCIÓN RECIENTE"
    elif retraso > 90:
        estado = "DATOS ATRASADOS"
    else:
        estado = "RECIBIENDO DATOS"
    return {
        "stream_activo": reciente,
        "estado_recepcion": estado,
        "datos_recientes": reciente and retraso is not None and (retraso <= 90),
        "antiguedad_datos_seg": round(retraso, 1) if retraso is not None else None,
        "canales_faltantes": faltantes,
        "canales_sin_recepcion": inactivos,
        "ultima_recepcion_utc": max(
            (v["recibido_utc"] for v in recepcion.values()), default=None
        ),
        "limite_recepcion_seg": 45,
        "limite_antiguedad_seg": 90,
    }


class StreamSismicoContinuo(EasySeedLinkClient):

    def __init__(
        self,
        server=SERVIDOR,
        buffer_segundos=BUFFER_SEGUNDOS,
        network=NETWORK,
        station=STATION,
        location=LOCATION,
        canales=None,
    ):
        self.network = network
        self.station = station
        self.location = location
        if canales is None:
            canales = CANALES
        self.canales = tuple(canales)
        self._buffer_segundos = buffer_segundos
        self._lock = threading.Lock()
        self._buffers = {canal: [] for canal in self.canales}
        self._thread = None
        self._ultimo_error = None
        self._recepcion_canales = {}
        self._ultima_ventana_gap = False
        self._ultima_ventana_inicio = None
        self._ultima_ventana_fin = None
        self._canales_reportados = set()
        self._ids_descartados = set()
        super().__init__("//" + server, autoconnect=False)

    @property
    def id_estacion(self):
        return f"{self.network}.{self.station}.{self.location}"

    def _es_trace_objetivo(self, trace):
        network = str(getattr(trace.stats, "network", "") or "")
        station = str(getattr(trace.stats, "station", "") or "")
        location = str(getattr(trace.stats, "location", "") or "")
        channel = str(getattr(trace.stats, "channel", "") or "")
        if network != self.network:
            return False
        if station != self.station:
            return False
        if location != self.location:
            return False
        if channel not in self.canales:
            return False
        return True

    def on_data(self, trace):
        trace_id = f"{trace.stats.network}.{trace.stats.station}.{trace.stats.location}.{trace.stats.channel}"
        if not self._es_trace_objetivo(trace):
            if trace_id not in self._ids_descartados:
                self._ids_descartados.add(trace_id)
                print(f"[INFO] Stream descartado: {trace_id}")
            return
        canal = trace.stats.channel
        fs = float(trace.stats.sampling_rate)
        if fs <= 0:
            print(f"[AVISO] {trace_id}: sampling rate invalido: {fs}")
            return
        if canal not in self._canales_reportados:
            self._canales_reportados.add(canal)
            print(f"[STREAM] {trace_id} | fs={fs:.3f} Hz")
        with self._lock:
            self._recepcion_canales[canal] = {
                "monotonic": time.monotonic(),
                "recibido_utc": str(UTCDateTime()),
                "fin_utc": float(trace.stats.endtime.timestamp),
            }
            self._ultimo_error = None
            self._buffers[canal].append(trace.copy())
            self._podar_segmentos(canal)

    def estado_recepcion(self):
        with self._lock:
            recepcion = {k: dict(v) for k, v in self._recepcion_canales.items()}
        return resumir_recepcion(self.canales, recepcion)

    def on_seedlink_error(self):
        self._ultimo_error = "Error de conexion SeedLink"

    def iniciar(self):
        self.conn.timeout = TIMEOUT_RED
        self.conn.netto = TIMEOUT_RED
        self.connect()
        ahora = UTCDateTime()
        begin = ahora - self._buffer_segundos
        self.conn.set_begin_time(begin.format_seedlink())
        for canal in self.canales:
            self.select_stream(self.network, self.station, canal)
        self._thread = threading.Thread(target=self.run, daemon=True)
        self._thread.start()

    def detener(self):
        # Terminar la recepción antes de cerrar evita reconexiones del hilo viejo.
        self.conn.terminate()
        hilo = self._thread
        if hilo is not None and hilo is not threading.current_thread():
            hilo.join(timeout=2.0)
        if hilo is None or not hilo.is_alive():
            try:
                self.close()
            except Exception:
                pass


    def _podar_segmentos(self, canal):
        segs = self._buffers.get(canal)
        if not segs:
            return
        max_end = max((tr.stats.endtime for tr in segs))
        umbral = max_end - self._buffer_segundos
        self._buffers[canal] = [tr for tr in segs if tr.stats.endtime >= umbral]

    def _copiar_segmentos(self, canal):
        with self._lock:
            return list(self._buffers.get(canal) or [])

    def _bloque_continuo_final(self, canal):
        segs = self._copiar_segmentos(canal)
        if not segs:
            return None
        ords = sorted(segs, key=lambda tr: (tr.stats.starttime, tr.stats.endtime))
        fs = float(ords[-1].stats.sampling_rate)
        if fs <= 0:
            return None
        dt = 1.0 / fs
        tolerancia_gap = FACTOR_GAP_MAXIMO * dt
        bloque = [ords[-1]]
        for i in range(len(ords) - 2, -1, -1):
            previo = ords[i]
            siguiente = bloque[0]
            fs_previo = float(previo.stats.sampling_rate)
            fs_siguiente = float(siguiente.stats.sampling_rate)
            if not np.isclose(fs_previo, fs_siguiente, atol=TOLERANCIA_FS, rtol=0.0):
                break
            inicio_esperado = previo.stats.endtime + dt
            diferencia = float(siguiente.stats.starttime - inicio_esperado)
            if diferencia > tolerancia_gap:
                break
            bloque.insert(0, previo)
        inicio = bloque[0].stats.starttime
        fin = max((tr.stats.endtime for tr in bloque))
        return (bloque, inicio, fin, fs)

    def obtener_contexto_crudo(self, segundos=BUFFER_SEGUNDOS):
        with self._lock:
            copia = {
                canal: list(self._buffers.get(canal) or []) for canal in self.canales
            }
        fines = [
            max((tr.stats.endtime for tr in segs)) for segs in copia.values() if segs
        ]
        if not fines:
            return None
        fin_ref = min(fines)
        inicio_ref = fin_ref - float(segundos)
        resultado = {
            "segundos_solicitados": float(segundos),
            "inicio_utc": None,
            "fin_utc": fin_ref,
            "segmentos": {},
            "huecos": [],
        }
        inicio_min = None
        for canal in self.canales:
            segs = sorted(
                copia.get(canal) or [],
                key=lambda tr: (tr.stats.starttime, tr.stats.endtime),
            )
            filtrados = [
                tr
                for tr in segs
                if tr.stats.endtime >= inicio_ref and tr.stats.starttime <= fin_ref
            ]
            lista = []
            fin_previo = None
            for tr in filtrados:
                fs = float(tr.stats.sampling_rate)
                datos = np.asarray(tr.data)
                if datos.size == 0:
                    continue
                inicio_tr = tr.stats.starttime
                fin_tr = tr.stats.endtime
                lista.append(
                    {
                        "inicio_utc": inicio_tr,
                        "fin_utc": fin_tr,
                        "frecuencia_hz": fs,
                        "n_muestras": int(datos.size),
                        "datos": datos,
                    }
                )
                if inicio_min is None or inicio_tr < inicio_min:
                    inicio_min = inicio_tr
                if fin_previo is not None:
                    dt = 1.0 / fs if fs > 0 else 0.0
                    diferencia = float(inicio_tr - fin_previo)
                    if diferencia > FACTOR_GAP_MAXIMO * dt:
                        resultado["huecos"].append(
                            {
                                "canal": canal,
                                "desde_utc": fin_previo,
                                "hasta_utc": inicio_tr,
                                "duracion_s": diferencia,
                                "frecuencia_hz": fs,
                                "muestras_faltantes": int(round(diferencia * fs)),
                            }
                        )
                if fin_previo is None:
                    fin_previo = fin_tr
                else:
                    fin_previo = max(fin_previo, fin_tr)
            resultado["segmentos"][canal] = lista
        resultado["inicio_utc"] = inicio_min
        return resultado

    def _intervalo_comun(self, segundos=VENTANA_SEGUNDOS):
        bloques = {}
        for canal in self.canales:
            bloque = self._bloque_continuo_final(canal)
            if bloque is None:
                return None
            bloques[canal] = bloque
        fin_comun = min((bloque[2] for bloque in bloques.values()))
        n_target = int(round(segundos * FRECUENCIA_TARGET))
        if n_target < 2:
            return None
        duracion_entre_muestras = (n_target - 1) / FRECUENCIA_TARGET
        inicio_ventana = fin_comun - duracion_entre_muestras
        fin_ventana = fin_comun
        for canal in self.canales:
            bloque = bloques[canal]
            inicio_bloque = bloque[1]
            fin_bloque = bloque[2]
            if inicio_bloque > inicio_ventana:
                return None
            if fin_bloque < fin_ventana:
                return None
        return (bloques, inicio_ventana, fin_ventana, n_target)

    def _extraer_canal_tiempo_real(
        self, bloque, inicio_ventana, fin_ventana, fs, canal
    ):
        dt = 1.0 / fs
        margen = dt * 0.51
        tiempos_partes = []
        datos_partes = []
        inicio_float = float(inicio_ventana.timestamp)
        fin_float = float(fin_ventana.timestamp)
        for tr in bloque:
            fs_trace = float(tr.stats.sampling_rate)
            if not np.isclose(fs_trace, fs, atol=TOLERANCIA_FS, rtol=0.0):
                print(
                    f"[AVISO] {canal}: sampling rate inconsistente {fs_trace} vs {fs}"
                )
                return (None, None, True)
            data = np.asarray(tr.data)
            n = len(data)
            if n == 0:
                continue
            inicio_trace = float(tr.stats.starttime.timestamp)
            tiempos = inicio_trace + np.arange(n, dtype=np.float64) / fs
            mascara = (tiempos >= inicio_float - margen) & (
                tiempos <= fin_float + margen
            )
            if not np.any(mascara):
                continue
            tiempos_partes.append(tiempos[mascara])
            datos_partes.append(data[mascara].astype(np.float64, copy=False))
        if not tiempos_partes:
            return (None, None, False)
        tiempos = np.concatenate(tiempos_partes)
        datos = np.concatenate(datos_partes)
        orden = np.argsort(tiempos, kind="stable")
        tiempos = tiempos[orden]
        datos = datos[orden]
        if len(tiempos) >= 2:
            separaciones = np.diff(tiempos)
            umbral_duplicado = FACTOR_DUPLICADO * dt
            conservar = np.ones(len(tiempos), dtype=bool)
            conservar[1:] = separaciones > umbral_duplicado
            tiempos = tiempos[conservar]
            datos = datos[conservar]
        if len(tiempos) < 2:
            return (None, None, False)
        diferencias = np.diff(tiempos)
        max_diferencia = float(np.max(diferencias))
        gap_maximo = FACTOR_GAP_MAXIMO * dt
        if max_diferencia > gap_maximo:
            indice_gap = int(np.argmax(diferencias))
            print(
                f"[AVISO] Gap real en {canal}: {max_diferencia:.6f}s alrededor de {UTCDateTime(tiempos[indice_gap])}"
            )
            return (None, None, True)
        if tiempos[0] > inicio_float + margen:
            print(f"[AVISO] {canal}: falta inicio de ventana")
            return (None, None, True)
        if tiempos[-1] < fin_float - margen:
            print(f"[AVISO] {canal}: falta final de ventana")
            return (None, None, True)
        return (tiempos, datos, False)

    def _remuestrear_canal(self, tiempos, datos, inicio_ventana, n_target, canal):
        inicio_float = float(inicio_ventana.timestamp)
        tiempos_objetivo = (
            inicio_float + np.arange(n_target, dtype=np.float64) / FRECUENCIA_TARGET
        )
        if tiempos_objetivo[0] < tiempos[0]:
            diferencia = tiempos[0] - tiempos_objetivo[0]
            fs_original_aprox = 1.0 / np.median(np.diff(tiempos))
            tolerancia = 0.55 / fs_original_aprox
            if diferencia > tolerancia:
                print(f"[AVISO] {canal}: target inicia fuera de cobertura")
                return None
        if tiempos_objetivo[-1] > tiempos[-1]:
            diferencia = tiempos_objetivo[-1] - tiempos[-1]
            fs_original_aprox = 1.0 / np.median(np.diff(tiempos))
            tolerancia = 0.55 / fs_original_aprox
            if diferencia > tolerancia:
                print(f"[AVISO] {canal}: target termina fuera de cobertura")
                return None
        data_100 = np.interp(tiempos_objetivo, tiempos, datos)
        if len(data_100) != n_target:
            print(
                f"[ERROR] {canal}: remuestreo genero {len(data_100)} muestras; se esperaban {n_target}"
            )
            return None
        if not np.all(np.isfinite(data_100)):
            print(f"[ERROR] {canal}: NaN/Inf despues del remuestreo")
            return None
        return data_100

    def _duracion_buffer(self, canal):
        segs = self._copiar_segmentos(canal)
        if not segs:
            return 0.0
        inicio = min((tr.stats.starttime for tr in segs))
        fin = max((tr.stats.endtime for tr in segs))
        return float(fin - inicio)

    def obtener_ventana(self, segundos=VENTANA_SEGUNDOS):
        self._ultima_ventana_gap = False
        comun = self._intervalo_comun(segundos)
        if comun is None:
            print(f"[AVISO] No hay {segundos}s comunes continuos")
            return None
        bloques, inicio_ventana, fin_ventana, n_target = comun
        columnas = []
        for canal in self.canales:
            bloque, inicio_bloque, fin_bloque, fs = bloques[canal]
            tiempos, datos, gap = self._extraer_canal_tiempo_real(
                bloque=bloque,
                inicio_ventana=inicio_ventana,
                fin_ventana=fin_ventana,
                fs=fs,
                canal=canal,
            )
            if gap:
                self._ultima_ventana_gap = True
                return None
            if tiempos is None or datos is None:
                print(f"[AVISO] {canal}: sin datos validos")
                return None
            data_100 = self._remuestrear_canal(
                tiempos=tiempos,
                datos=datos,
                inicio_ventana=inicio_ventana,
                n_target=n_target,
                canal=canal,
            )
            if data_100 is None:
                self._ultima_ventana_gap = True
                return None
            columnas.append(data_100)
        X = np.column_stack(columnas)
        X = X.astype(np.float32, copy=False)
        shape_esperado = (n_target, len(self.canales))
        if X.shape != shape_esperado:
            print(f"[ERROR] Shape final: {X.shape}; esperado: {shape_esperado}")
            return None
        if not np.all(np.isfinite(X)):
            print("[ERROR] Ventana contiene NaN/Inf")
            return None
        self._ultima_ventana_inicio = inicio_ventana
        self._ultima_ventana_fin = fin_ventana
        return X

    def _ventana_tiempos(self):
        return (self._ultima_ventana_inicio, self._ultima_ventana_fin)
