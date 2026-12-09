# Gestión de conexiones con las estaciones

import threading
import time

from servicios.stream_continuo import StreamSismicoContinuo

ESTACIONES = {
    "EC.ARNL": {
        "network": "EC",
        "station": "ARNL",
        "location": "",
        "canales": ("HHE", "HHN", "HHZ"),
        "latitud": -3.5478,
        "longitud": -80.067001,
        "nombre": "Arenillas",
        "pais": "Ecuador",
        "validacion": "En evaluación · recepción y prueba histórica inicial verificadas",
    },
    "EC.COHC": {
        "network": "EC",
        "station": "COHC",
        "location": "",
        "canales": ("HHE", "HHN", "HHZ"),
        "latitud": -2.4661,
        "longitud": -79.257401,
        "nombre": "Cochancay",
        "pais": "Ecuador",
        "validacion": "En evaluación · recepción y prueba histórica inicial verificadas",
    },
    "II.NNA.00": {
        "network": "II",
        "station": "NNA",
        "location": "00",
        "canales": ("BH1", "BH2", "BHZ"),
        "latitud": -11.9875,
        "longitud": -76.8422,
        "nombre": "Ñaña (Lima)",
        "pais": "Perú",
    },
    "GT.LPAZ.00": {
        "network": "GT",
        "station": "LPAZ",
        "location": "00",
        "canales": ("BHE", "BHN", "BHZ"),
        "latitud": -16.2879,
        "longitud": -68.1307,
        "nombre": "La Paz",
        "pais": "Bolivia",
    },
    "IU.OTAV.00": {
        "network": "IU",
        "station": "OTAV",
        "location": "00",
        "canales": ("BH1", "BH2", "BHZ"),
        "latitud": 0.2376,
        "longitud": -78.4508,
        "nombre": "Otavalo",
        "pais": "Ecuador",
    },
    "C1.AP01": {
        "network": "C1",
        "station": "AP01",
        "location": "",
        "canales": ("BHE", "BHN", "BHZ"),
        "latitud": -18.3708,
        "longitud": -70.342,
        "nombre": "Chacalluta (Arica)",
        "pais": "Chile",
    },
    "C.GO01": {
        "network": "C",
        "station": "GO01",
        "location": "",
        "canales": ("BHE", "BHN", "BHZ"),
        "latitud": -19.6685,
        "longitud": -69.1942,
        "nombre": "Chusmiza",
        "pais": "Chile",
    },
}

MAX_CICLOS_SIN_AVANCE = 3
ESPERA_INICIAL_SEGUNDOS = 90.0
INTERVALO_REINTENTO_SEGUNDOS = 60.0


class GestorMultiEstacion:

    def __init__(self, estaciones=None):
        self.estaciones = estaciones if estaciones is not None else ESTACIONES
        self.streams = {
            id_estacion: self._construir_stream(id_estacion)
            for id_estacion in self.estaciones
        }
        self._activo = False
        self._conexion_lock = threading.Lock()
        self._conectando = set()
        self._ultimo_intento = {}
        self.ultimo_fin = {id_estacion: None for id_estacion in self.estaciones}
        self.ciclos_sin_avance = {id_estacion: 0 for id_estacion in self.estaciones}

    def _construir_stream(self, id_estacion):
        config = self.estaciones[id_estacion]
        return StreamSismicoContinuo(
            network=config["network"],
            station=config["station"],
            location=config["location"],
            canales=config["canales"],
        )

    def _reiniciar_estacion(self, id_estacion):
        # Cada estación reconecta en su propio hilo para no bloquear el monitor.
        with self._conexion_lock:
            if not self._activo or id_estacion in self._conectando:
                return
            self._conectando.add(id_estacion)
            self._ultimo_intento[id_estacion] = time.monotonic()
        threading.Thread(
            target=self._conectar_estacion, args=(id_estacion,), daemon=True
        ).start()

    def _conectar_estacion(self, id_estacion):
        nuevo = None
        try:
            actual = self.streams.get(id_estacion)
            if actual is not None:
                actual.detener()
            nuevo = self._construir_stream(id_estacion)
            with self._conexion_lock:
                if not self._activo:
                    return
                self.streams[id_estacion] = nuevo
                self.ultimo_fin[id_estacion] = None
                self.ciclos_sin_avance[id_estacion] = 0
            nuevo.iniciar()
            with self._conexion_lock:
                activo = self._activo
            if activo:
                print(f"[OK] {id_estacion}: conexion iniciada")
            else:
                nuevo.detener()
        except Exception as exc:
            if nuevo is not None:
                nuevo.detener()
            print(f"[AVISO] {id_estacion}: conexion fallida, se reintentara: {exc}")
        finally:
            with self._conexion_lock:
                self._conectando.discard(id_estacion)

    def _revisar_conexion(self, id_estacion, stream):
        ahora = time.monotonic()
        with self._conexion_lock:
            if not self._activo or id_estacion in self._conectando:
                return
            transcurrido = ahora - self._ultimo_intento.get(id_estacion, ahora)
        if transcurrido < INTERVALO_REINTENTO_SEGUNDOS:
            return
        recepcion = stream.estado_recepcion()
        hilo = stream._thread
        sin_hilo = hilo is None or not hilo.is_alive()
        sin_recepcion = bool(recepcion.get("canales_sin_recepcion"))
        incompleta = bool(recepcion.get("canales_faltantes"))
        if sin_hilo or sin_recepcion or (
            incompleta and transcurrido >= ESPERA_INICIAL_SEGUNDOS
        ):
            print(f"[AVISO] {id_estacion}: sin recepcion completa; reintentando conexion")
            self._reiniciar_estacion(id_estacion)


    def ids_estaciones(self):
        return tuple(self.estaciones.keys())

    def obtener_stream(self, id_estacion):
        return self.streams.get(id_estacion)

    def iniciar(self):
        with self._conexion_lock:
            self._activo = True
        for id_estacion in self.estaciones:
            self._reiniciar_estacion(id_estacion)


    def detener(self):
        with self._conexion_lock:
            self._activo = False
        for id_estacion, stream in list(self.streams.items()):
            try:
                stream.detener()
            except Exception as exc:
                print(f"[AVISO] {id_estacion}: no se pudo detener: {exc}")


    def obtener_ventanas(self):
        resultado = {}
        for id_estacion, stream in list(self.streams.items()):
            self._revisar_conexion(id_estacion, stream)
            ventana = stream.obtener_ventana()
            if ventana is None:
                continue
            inicio, fin = stream._ventana_tiempos()
            ultimo = self.ultimo_fin.get(id_estacion)
            if ultimo is None or fin > ultimo:
                self.ultimo_fin[id_estacion] = fin
                self.ciclos_sin_avance[id_estacion] = 0
            else:
                self.ciclos_sin_avance[id_estacion] = (
                    self.ciclos_sin_avance.get(id_estacion, 0) + 1
                )
                if self.ciclos_sin_avance[id_estacion] >= MAX_CICLOS_SIN_AVANCE:
                    self._reiniciar_estacion(id_estacion)
                    continue
            config = self.estaciones.get(id_estacion, {})
            resultado[id_estacion] = {
                "ventana": ventana,
                "inicio": inicio,
                "fin": fin,
                "latitud": config.get("latitud"),
                "longitud": config.get("longitud"),
                "canales": stream.canales,
            }
        return resultado

    def obtener_contexto(self, id_estacion, segundos=120):
        stream = self.streams.get(id_estacion)
        if stream is None:
            return None
        return stream.obtener_contexto_crudo(segundos=segundos)

    def estado_buffers(self):
        resultado = {}
        for id_estacion, stream in self.streams.items():
            resultado[id_estacion] = {
                canal: stream._duracion_buffer(canal) for canal in stream.canales
            }
        return resultado
