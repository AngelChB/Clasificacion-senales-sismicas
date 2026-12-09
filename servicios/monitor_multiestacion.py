# Monitoreo simultáneo de las estaciones

import csv
import os
import threading
from obspy import UTCDateTime
from servicios.multiestacion import GestorMultiEstacion
from servicios.detector_multiestacion import DetectorMultiEstacion
from servicios.procesador_estacion import procesar_estacion
from servicios.diagnostico_ventanas import (
    guardar_ventana,
    guardar_contexto,
    DIAG_CONTEXTO_SEGUNDOS,
)
from servicios.stream_continuo import FRECUENCIA_TARGET

ESPERA_PICKER_SEGUNDOS = 15.0

INTERVALO_CICLO_SEG = 5.0

RUTA_HISTORIAL_DETECTOR_MULTI = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "data", "historial_detector_multi.csv"
)

COLUMNAS_HISTORIAL_DETECTOR = [
    "fecha_utc",
    "id_estacion",
    "prob_sismo",
    "prob_ruido",
    "clasificacion",
    "consecutivas",
    "evento_activo",
    "eventos_confirmados",
]

RUTA_RESULTADOS_ESTACION_MULTI = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "data", "resultados_estacion_multi.csv"
)

COLUMNAS_RESULTADOS_ESTACION_MULTI = [
    "id_registro",
    "id_estacion",
    "tiempo_confirmacion",
    "inicio_utc",
    "fin_utc",
    "picker_status",
    "picker_valido",
    "p_segundos",
    "s_segundos",
    "sp_segundos",
    "tiempo_p_utc",
    "tiempo_s_utc",
    "prob_p",
    "prob_s",
]


class MonitorMultiEstacion:

    def __init__(self, gestor=None, detector=None):
        self.gestor = gestor if gestor is not None else GestorMultiEstacion()
        self.detector = detector if detector is not None else DetectorMultiEstacion()
        self.pendientes = {id_estacion: [] for id_estacion in self.detector.estado}
        self._episodio_por_estacion = {
            id_estacion: None for id_estacion in self.detector.estado
        }
        self.tiempo_actual = None
        self._detener_event = threading.Event()
        self._estado_lock = threading.Lock()
        self.ultimo_resultado_detector = {}
        self._proximo_id_registro = None

    def detener(self):
        self._detener_event.set()

    def _guardar_ultimo_resultado_detector(self, resultado):
        id_estacion = resultado.get("estacion")
        if not id_estacion:
            return
        with self._estado_lock:
            self.ultimo_resultado_detector[id_estacion] = {
                "prob_sismo": resultado.get("probabilidad_sismo"),
                "prob_ruido": resultado.get("probabilidad_ruido"),
                "clasificacion": resultado.get("clasificacion"),
                "consecutivas": resultado.get("consecutivas"),
                "inicio_utc": resultado.get("inicio_utc"),
                "fin_utc": resultado.get("fin_utc"),
                "ventana_procesada": bool(resultado.get("procesado")),
            }

    def _guardar_historial_detector(self, resultado):
        id_estacion = resultado.get("estacion")
        if not id_estacion:
            return
        fecha_utc = ""
        fin_utc = resultado.get("fin_utc")
        if fin_utc is not None:
            fecha_utc = str(fin_utc)
        estado_estacion = self.detector.estado.get(id_estacion, {})
        fila = [
            fecha_utc,
            id_estacion,
            resultado.get("probabilidad_sismo"),
            resultado.get("probabilidad_ruido"),
            resultado.get("clasificacion"),
            resultado.get("consecutivas"),
            estado_estacion.get("evento_activo"),
            estado_estacion.get("eventos_confirmados"),
        ]
        try:
            carpeta = os.path.dirname(RUTA_HISTORIAL_DETECTOR_MULTI)
            if carpeta:
                os.makedirs(carpeta, exist_ok=True)
            archivo_existe = os.path.exists(RUTA_HISTORIAL_DETECTOR_MULTI)
            archivo_vacio = (
                not archivo_existe
                or os.path.getsize(RUTA_HISTORIAL_DETECTOR_MULTI) == 0
            )
            with open(
                RUTA_HISTORIAL_DETECTOR_MULTI, "a", newline="", encoding="utf-8"
            ) as archivo:
                writer = csv.writer(archivo)
                if archivo_vacio:
                    writer.writerow(COLUMNAS_HISTORIAL_DETECTOR)
                writer.writerow(fila)
        except Exception as exc:
            print(f"[AVISO] No se pudo guardar historial multiestacion en CSV: {exc}")

    def _leer_id_registro_maximo(self):
        max_id = 0
        try:
            if not os.path.exists(RUTA_RESULTADOS_ESTACION_MULTI):
                return 0
            if os.path.getsize(RUTA_RESULTADOS_ESTACION_MULTI) == 0:
                return 0
            with open(
                RUTA_RESULTADOS_ESTACION_MULTI, "r", encoding="utf-8", newline=""
            ) as archivo:
                for fila in csv.DictReader(archivo):
                    try:
                        actual = int(fila.get("id_registro"))
                    except (TypeError, ValueError):
                        continue
                    if actual > max_id:
                        max_id = actual
        except Exception:
            return 0
        return max_id

    def _siguiente_id_registro(self):
        if self._proximo_id_registro is None:
            self._proximo_id_registro = self._leer_id_registro_maximo() + 1
        id_registro = self._proximo_id_registro
        self._proximo_id_registro += 1
        return id_registro

    def _guardar_resultado_estacion_multi(self, resultado, pendiente):
        id_registro = self._siguiente_id_registro()
        picker_valido = resultado.get("picker_valido")
        picker_status = "ok" if picker_valido else "no_valido"
        fila = [
            id_registro,
            resultado.get("estacion"),
            pendiente.get("tiempo_confirmacion") if pendiente else None,
            resultado.get("inicio_utc"),
            resultado.get("fin_utc"),
            picker_status,
            picker_valido,
            resultado.get("p_segundos"),
            resultado.get("s_segundos"),
            resultado.get("sp_segundos"),
            resultado.get("tiempo_p_utc"),
            resultado.get("tiempo_s_utc"),
            resultado.get("prob_p"),
            resultado.get("prob_s"),
        ]
        try:
            carpeta = os.path.dirname(RUTA_RESULTADOS_ESTACION_MULTI)
            if carpeta:
                os.makedirs(carpeta, exist_ok=True)
            archivo_existe = os.path.exists(RUTA_RESULTADOS_ESTACION_MULTI)
            archivo_vacio = (
                not archivo_existe
                or os.path.getsize(RUTA_RESULTADOS_ESTACION_MULTI) == 0
            )
            with open(
                RUTA_RESULTADOS_ESTACION_MULTI, "a", newline="", encoding="utf-8"
            ) as archivo:
                writer = csv.writer(archivo)
                if archivo_vacio:
                    writer.writerow(COLUMNAS_RESULTADOS_ESTACION_MULTI)
                writer.writerow(fila)
        except Exception as exc:
            print(f"[AVISO] No se pudo guardar resultado estacion multi en CSV: {exc}")

    @staticmethod
    def _fecha_estable(valor):
        if valor is None:
            return None
        try:
            texto = str(valor)
        except Exception:
            return None
        if texto.strip() == "":
            return None
        return texto

    def obtener_estado_multiestacion(self):
        with self._estado_lock:
            ultimos = {
                id_estacion: dict(metadata)
                for id_estacion, metadata in self.ultimo_resultado_detector.items()
            }
        detector_estado = self.detector.estado
        try:
            buffers = self.gestor.estado_buffers()
        except Exception:
            buffers = {}
        estaciones = {}
        for id_estacion in detector_estado:
            meta = ultimos.get(id_estacion, {})
            det = detector_estado.get(id_estacion, {})
            fin_meta = meta.get("fin_utc")
            if fin_meta is None:
                fin_meta = det.get("ultimo_fin")
            stream = self.gestor.streams.get(id_estacion)
            recepcion = (
                stream.estado_recepcion()
                if stream
                else {
                    "stream_activo": False,
                    "datos_recientes": False,
                    "estado_recepcion": "ESPERANDO DATOS",
                }
            )
            try:
                edad_clasificacion = (
                    max(0.0, float(UTCDateTime() - UTCDateTime(fin_meta)))
                    if fin_meta is not None
                    else None
                )
            except (TypeError, ValueError):
                edad_clasificacion = None
            recepcion["clasificacion_actual"] = bool(
                recepcion.get("datos_recientes")
                and meta.get("clasificacion")
                and (edad_clasificacion is not None)
                and (edad_clasificacion <= 120)
            )
            recepcion["antiguedad_clasificacion_seg"] = edad_clasificacion
            estaciones[id_estacion] = {
                "id_estacion": id_estacion,
                "nombre": self.gestor.estaciones[id_estacion].get(
                    "nombre", id_estacion
                ),
                "pais": self.gestor.estaciones[id_estacion].get("pais", ""),
                "validacion": self.gestor.estaciones[id_estacion].get(
                    "validacion", "Configuración existente"
                ),
                "prob_sismo": meta.get("prob_sismo"),
                "prob_ruido": meta.get("prob_ruido"),
                "clasificacion": meta.get("clasificacion"),
                "consecutivas": det.get("consecutivas_sismo"),
                "evento_activo": det.get("evento_activo"),
                "eventos_confirmados": det.get("eventos_confirmados"),
                "ultimo_inicio": self._fecha_estable(meta.get("inicio_utc")),
                "ultimo_fin": self._fecha_estable(fin_meta),
                "ventana_procesada": meta.get("ventana_procesada"),
                "buffer": buffers.get(id_estacion),
                **recepcion,
            }
        return {
            "status": "ok",
            "total_estaciones": len(estaciones),
            "estaciones": estaciones,
        }

    def _registrar_pendiente(self, id_estacion, fin_utc, evento_id, episodio=None):
        self.pendientes[id_estacion].append(
            {
                "estacion": id_estacion,
                "tiempo_confirmacion": fin_utc,
                "tiempo_objetivo": fin_utc + ESPERA_PICKER_SEGUNDOS,
                "evento_id": evento_id,
                "episodio": episodio,
            }
        )

    def _nuevo_evento_id(self, id_estacion, fin_utc):
        base = id_estacion.replace(".", "-")
        if fin_utc is None:
            marca = "sin_fecha"
        else:
            marca = fin_utc.strftime("%Y%m%d_%H%M%S_%f")
        return f"{base}_{marca}"

    def _canales_estacion(self, id_estacion):
        config = self.gestor.estaciones.get(id_estacion, {})
        return config.get("canales") or []

    def _guardar_ventana_diag(
        self,
        evento_id,
        tipo,
        X,
        inicio_utc,
        fin_utc,
        id_estacion,
        resultados,
        extra=None,
    ):
        try:
            guardar_ventana(
                evento_id=evento_id,
                tipo=tipo,
                X=X,
                inicio_utc=inicio_utc,
                fin_utc=fin_utc,
                estacion=id_estacion,
                canales=self._canales_estacion(id_estacion),
                fs_hz=FRECUENCIA_TARGET,
                resultados=resultados,
                extra=extra or {},
            )
        except Exception as e:
            print(f"[AVISO] diagnostico de ventana fallo: {e}")

    def _guardar_contexto_diag(self, evento_id, id_estacion, pendiente):
        try:
            contexto = self.gestor.obtener_contexto(
                id_estacion=id_estacion, segundos=DIAG_CONTEXTO_SEGUNDOS
            )
            if contexto is None:
                return
            episodio = (pendiente or {}).get("episodio") or {}
            guardar_contexto(
                evento_id=evento_id,
                contexto=contexto,
                estacion=id_estacion,
                canales=self._canales_estacion(id_estacion),
                extra={
                    "episodio": {
                        "episodio_inicio_utc": episodio.get("episodio_inicio_utc"),
                        "episodio_fin_utc": episodio.get("episodio_fin_utc"),
                        "nota_llegada_p": "desconocida (no es la llegada P fisica)",
                    },
                    "tiempo_confirmacion_utc": (pendiente or {}).get(
                        "tiempo_confirmacion"
                    ),
                },
            )
        except Exception as e:
            print(f"[AVISO] diagnostico de contexto fallo: {e}")

    def _procesar_pendiente(
        self, id_estacion, pendiente, X_actual, inicio_actual, fin_actual
    ):
        resultado = procesar_estacion(
            id_estacion=id_estacion,
            X=X_actual,
            inicio_utc=inicio_actual,
            fin_utc=fin_actual,
        )
        if resultado.get("status") == "error":
            print(
                f"[AVISO] {id_estacion}: procesar_estacion error: {resultado.get('motivo')}"
            )
            return
        self._guardar_resultado_estacion_multi(resultado, pendiente)
        self._guardar_ventana_diag(
            evento_id=pendiente.get("evento_id"),
            tipo="picker",
            X=X_actual,
            inicio_utc=inicio_actual,
            fin_utc=fin_actual,
            id_estacion=id_estacion,
            resultados=resultado,
            extra={"episodio": (pendiente or {}).get("episodio") or {}},
        )
        self._guardar_contexto_diag(
            evento_id=pendiente.get("evento_id"),
            id_estacion=id_estacion,
            pendiente=pendiente,
        )

    def _procesar_pendientes(self, id_estacion, X_actual, inicio_actual, fin_actual):
        pendientes_restantes = []
        for pendiente in self.pendientes[id_estacion]:
            if fin_actual is not None and fin_actual >= pendiente["tiempo_objetivo"]:
                print(f"[PICKER] {id_estacion}: ventana lista (fin >= objetivo)")
                try:
                    self._procesar_pendiente(
                        id_estacion=id_estacion,
                        pendiente=pendiente,
                        X_actual=X_actual,
                        inicio_actual=inicio_actual,
                        fin_actual=fin_actual,
                    )
                except Exception as e:
                    print(f"[AVISO] {id_estacion}: fallo pendiente: {e}")
                continue
            pendientes_restantes.append(pendiente)
        self.pendientes[id_estacion] = pendientes_restantes

    def _procesar_detector(self, id_estacion, X_actual, inicio_actual, fin_actual):
        resultado = self.detector.procesar_ventana(
            id_estacion=id_estacion,
            X=X_actual,
            inicio_utc=inicio_actual,
            fin_utc=fin_actual,
        )
        if resultado.get("status") == "error":
            print(f"[AVISO] {id_estacion}: detector error: {resultado.get('motivo')}")
            return
        if not resultado.get("procesado"):
            print(f"{id_estacion}: ventana repetida, sin inferencia.")
            return
        self._guardar_ultimo_resultado_detector(resultado)
        positivo = bool(resultado.get("positivo"))
        if positivo and resultado.get("consecutivas") == 1:
            self._episodio_por_estacion[id_estacion] = {
                "episodio_inicio_utc": inicio_actual,
                "episodio_fin_utc": fin_actual,
            }
        elif not positivo:
            self._episodio_por_estacion[id_estacion] = None
        self._guardar_historial_detector(resultado)
        print(
            f"{id_estacion}: prob sismo {resultado.get('probabilidad_sismo')} | {resultado.get('clasificacion')}"
        )
        if resultado.get("evento_nuevo"):
            evento_id = self._nuevo_evento_id(
                id_estacion=id_estacion, fin_utc=fin_actual
            )
            episodio = self._episodio_por_estacion.get(id_estacion) or {}
            self._guardar_ventana_diag(
                evento_id=evento_id,
                tipo="confirmacion",
                X=X_actual,
                inicio_utc=inicio_actual,
                fin_utc=fin_actual,
                id_estacion=id_estacion,
                resultados=resultado,
                extra={"episodio": episodio},
            )
            self._registrar_pendiente(
                id_estacion=id_estacion,
                fin_utc=fin_actual,
                evento_id=evento_id,
                episodio=episodio,
            )
            print()
            print(f">>> NUEVO EVENTO DETECTADO EN {id_estacion} <<<")
            print(
                f"[PICKER] Pendiente programado para {fin_actual + ESPERA_PICKER_SEGUNDOS}"
            )
            print(
                f"[PICKER] Esperando {ESPERA_PICKER_SEGUNDOS:.0f}s de senal posterior..."
            )

    def ejecutar(self):
        self._detener_event.clear()
        print("=" * 60)
        print("  MONITOR MULTIESTACION")
        print(f"  Espera Picker: {ESPERA_PICKER_SEGUNDOS:.0f}s")
        print(f"  Intervalo: {INTERVALO_CICLO_SEG:.0f}s")
        print("=" * 60)
        for id_estacion in self.detector.estado:
            print(f"  - {id_estacion}")
        print("=" * 60)
        print("Iniciando estaciones...")
        self.gestor.iniciar()
        try:
            while not self._detener_event.is_set():
                self._detener_event.wait(INTERVALO_CICLO_SEG)
                print("=" * 60)
                print("CICLO DE PROCESAMIENTO")
                print("=" * 60)
                try:
                    ventanas = self.gestor.obtener_ventanas()
                except Exception as e:
                    print(f"[AVISO] Error al obtener ventanas: {e}")
                    continue
                if ventanas:
                    self.tiempo_actual = max(
                        (info["fin"] for info in ventanas.values())
                    )
                if not ventanas:
                    print("[AVISO] Sin ventanas validas aun")
                    continue
                for id_estacion, info in ventanas.items():
                    try:
                        X_actual = info["ventana"]
                        inicio_actual = info["inicio"]
                        fin_actual = info["fin"]
                        self._procesar_pendientes(
                            id_estacion=id_estacion,
                            X_actual=X_actual,
                            inicio_actual=inicio_actual,
                            fin_actual=fin_actual,
                        )
                        self._procesar_detector(
                            id_estacion=id_estacion,
                            X_actual=X_actual,
                            inicio_actual=inicio_actual,
                            fin_actual=fin_actual,
                        )
                    except Exception as e:
                        print(f"\n[AVISO] {id_estacion}: fallo: {e}")
                        continue
        except KeyboardInterrupt:
            print("\nMonitor detenido por el usuario.")
        finally:
            self.gestor.detener()
            print("Programa cerrado limpiamente.")
