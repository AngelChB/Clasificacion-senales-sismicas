# Clasificación de señales sísmicas

Aplicación web en Python que clasifica señales sísmicas como **sismo** o **ruido** con redes neuronales, marca la llegada de las **ondas P y S** y calcula un **pronóstico de actividad por zonas del Perú** con cadenas de Markov. Es un proyecto académico.

> No es un sistema de alerta oficial. Los resultados no sustituyen la información del Instituto Geofísico del Perú (IGP).

## Qué hace

| Módulo | Descripción |
|---|---|
| Monitoreo en vivo | Recibe datos de 5 estaciones por SeedLink y clasifica ventanas de 60 s de las tres componentes. Un sismo se confirma cuando tres ventanas consecutivas superan el umbral de 0,50. |
| Analizar señal | Sube un archivo `.txt` del IGP (con su cabecera y tres componentes) o un `.npy` preparado de 6000 × 3 muestras. Se analizan ventanas de 60 s con avance de 5 s. |
| Llegada de ondas P y S | Un segundo modelo marca los instantes de llegada de P y S y calcula el tiempo S−P. |
| Pronóstico por zonas | Cadena de Markov por zona latitudinal (norte, centro y sur) a 1 día y 7 días, calculada con el catálogo de sismos del IGP. |
| Demostración histórica | Ejecuta los modelos sobre sismos del Perú ya almacenados y los compara con el catálogo de referencia. |
| Ondas en vivo | Visor de estaciones Raspberry Shake de distintas regiones del Perú. |

Cada ventana se prepara a 100 Hz con forma 6000 × 3. La aplicación no calcula magnitud ni ubicación de los eventos que detecta.

## Capturas

Portada con el monitoreo en tiempo real de la red de estaciones:

![Portada y monitoreo en tiempo real](docs/01-portada.png)

Pronóstico probabilístico por zona (cadena de Markov, a 1 y 7 días):

![Pronóstico probabilístico por zonas](docs/03-pronostico-markov.png)

Mapa del Perú con las zonas latitudinales y la probabilidad de actividad ALTA:

![Mapa probabilístico por zonas](docs/02-mapa-pronostico.png)

Visor de ondas en vivo de una estación Raspberry Shake (contenido del proveedor):

![Ondas en vivo](docs/04-ondas-en-vivo.png)

## Fuentes de datos y atribución

- **Instituto Geofísico del Perú (IGP):** catálogo de sismos reportados y registros de estaciones en formato `.txt`. Servicio de consulta: <https://ide.igp.gob.pe>.
- **EarthScope (SeedLink, `rtserve.earthscope.org`):** señales en tiempo real de las estaciones EC.ARNL, EC.COHC, II.NNA, GT.LPAZ e IU.OTAV, de las redes EC, II, GT e IU.
- **Raspberry Shake:** el visor de la página "Ondas en vivo" es el DataView oficial incrustado. <https://raspberryshake.org>.
- **USGS:** catálogo de referencia que usa la demostración histórica.

Los datos pertenecen a sus instituciones. Este repositorio no incluye catálogos ni registros sísmicos; consulta las condiciones de uso de cada fuente.

## Requisitos

- Windows con **Python 3.12 de 64 bits** y el lanzador `py`.
- Conexión a internet para el monitoreo en vivo y la actualización del catálogo.
- Espacio para TensorFlow y las demás dependencias (varios cientos de MB).

## Instalación y uso

```bat
instalar.bat
iniciar.bat
```

`instalar.bat` crea el entorno virtual `venv` e instala `requirements.txt`. `iniciar.bat` arranca el servidor; cuando aparezca el mensaje `Running on...`, abre <http://127.0.0.1:5000>. La primera carga tarda porque TensorFlow se inicia al arrancar. El servidor escucha solo en tu equipo.

## Pruebas

```bat
venv\Scripts\python.exe -m pip install -r requirements-dev.txt
venv\Scripts\python.exe -m pytest
```

Son 57 pruebas que no cargan los modelos ni usan internet, así que corren en unos 15 segundos. Cubren la regla de confirmación del detector (umbral 0,50 y tres ventanas seguidas), la preparación de la señal, la lectura de archivos del IGP, la asignación de sismos a zonas por latitud y el cálculo del pronóstico de Markov. Las pruebas del pronóstico trabajan en una carpeta temporal y no tocan tu `data/`.

## Datos que no vienen en el repositorio

La carpeta `data/` se llena sola al usar la aplicación (historial, cachés y resultados). Dos módulos necesitan archivos que debes aportar tú:

- **Pronóstico por zonas:** requiere `data/catalogo_sismos_peru.xlsx`, un catálogo histórico de sismos del Perú con las columnas `fecha UTC`, `latitud (º)`, `longitud (º)` y `magnitud (M)`. El botón "Actualizar datos del IGP" solo agrega los días recientes a esa base. Sin el archivo, el resto de la aplicación funciona y el pronóstico queda como no disponible.
- **Demostración histórica:** requiere señales y validaciones almacenadas en `data/`. Sin ellas, la página indica que no hay eventos disponibles.

## Estructura

```
app.py              Servidor Flask y rutas
servicios/          Detector, picker P/S, monitor multiestación, Markov, actualización IGP
modelos/            Modelos .keras y configuración del picker
templates/          Páginas HTML (Jinja2)
static/             Estilos, JavaScript, mapa del Perú y librerías locales
tests/              Pruebas automáticas (pytest)
data/               Datos generados (no versionados)
```

## Tecnologías

Python 3.12, Flask, TensorFlow/Keras, ObsPy, NumPy, SciPy, pandas, scikit-learn, pytest, Bootstrap 5 e IBM Plex (ambas incluidas en `static/vendor`).

## Limitaciones

- Los modelos no se han evaluado de forma independiente en este repositorio; las salidas de cada ventana no miden la precisión general.
- El pronóstico por zonas describe estados de actividad con una cadena de Markov entrenada con 2011-2024; no predice sismos concretos. `servicios/markov_peru.py` imprime en consola una validación con 2025 (exactitud y puntaje de Brier) que no se guarda en ningún archivo.
- Se probó solo en Windows.
