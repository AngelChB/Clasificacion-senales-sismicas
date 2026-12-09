# Pronóstico por zonas mediante cadenas de Markov

from pathlib import Path
import pandas as pd
import numpy as np
import json

BASE_DIR = Path(__file__).resolve().parent.parent


def actualizar_pronostico_markov(datos=None, fecha_corte=None, metadata=None):
    archivo = BASE_DIR / "data" / "catalogo_sismos_peru.xlsx"
    print("Leyendo:", archivo)
    df = pd.read_excel(archivo) if datos is None else datos.copy()
    print("\nColumnas:")
    print(df.columns.tolist())
    df["fecha UTC"] = pd.to_datetime(df["fecha UTC"], errors="raise").dt.normalize()

    def obtener_zona(latitud):
        if latitud >= -7:
            return "NORTE"
        elif latitud >= -13:
            return "CENTRO"
        else:
            return "SUR"

    df["zona"] = df["latitud (º)"].apply(obtener_zona)
    print("\nEVENTOS POR ZONA")
    print(df["zona"].value_counts())
    df["energia_relativa"] = 10 ** (1.5 * df["magnitud (M)"])
    diario = (
        df.groupby(["fecha UTC", "zona"])
        .agg(
            cantidad=("magnitud (M)", "count"),
            magnitud_max=("magnitud (M)", "max"),
            magnitud_prom=("magnitud (M)", "mean"),
            energia_total=("energia_relativa", "sum"),
        )
        .reset_index()
    )
    fecha_inicio = df["fecha UTC"].min()
    fecha_fin = pd.Timestamp(fecha_corte) if fecha_corte else df["fecha UTC"].max()
    if (df["fecha UTC"] > fecha_fin).any():
        raise ValueError(
            "El catálogo contiene días posteriores al corte del pronóstico."
        )
    fechas = pd.date_range(start=fecha_inicio, end=fecha_fin, freq="D")
    zonas = ["NORTE", "CENTRO", "SUR"]
    indice_completo = pd.MultiIndex.from_product(
        [fechas, zonas], names=["fecha UTC", "zona"]
    )
    diario = (
        diario.set_index(["fecha UTC", "zona"]).reindex(indice_completo).reset_index()
    )
    diario["cantidad"] = diario["cantidad"].fillna(0).astype(int)
    diario["magnitud_max"] = diario["magnitud_max"].fillna(0)
    diario["magnitud_prom"] = diario["magnitud_prom"].fillna(0)
    diario["energia_total"] = diario["energia_total"].fillna(0)
    diario["actividad"] = np.log10(1 + diario["energia_total"])
    train = diario[
        (diario["fecha UTC"].dt.year >= 2011) & (diario["fecha UTC"].dt.year <= 2024)
    ].copy()
    print("\nPERIODO DE ENTRENAMIENTO")
    print(train["fecha UTC"].min(), "hasta", train["fecha UTC"].max())
    umbrales = {}
    print("\nUMBRALES DE ACTIVIDAD")
    for zona in zonas:
        valores = train[(train["zona"] == zona) & (train["actividad"] > 0)]["actividad"]
        t1 = valores.quantile(0.33)
        t2 = valores.quantile(0.67)
        umbrales[zona] = (t1, t2)
        print(f"{zona}: T1={t1:.4f} | T2={t2:.4f}")

    def obtener_estado(fila):
        actividad = fila["actividad"]
        zona = fila["zona"]
        t1, t2 = umbrales[zona]
        if actividad == 0:
            return "BAJA"
        elif actividad < t1:
            return "BAJA"
        elif actividad < t2:
            return "MEDIA"
        else:
            return "ALTA"

    diario["estado"] = diario.apply(obtener_estado, axis=1)
    print("\nPRIMEROS REGISTROS DIARIOS")
    print(
        diario[
            [
                "fecha UTC",
                "zona",
                "cantidad",
                "magnitud_max",
                "magnitud_prom",
                "actividad",
                "estado",
            ]
        ].head(20)
    )
    print("\nCANTIDAD DE DÍAS POR ESTADO")
    print(diario.groupby(["zona", "estado"]).size().unstack(fill_value=0))
    print("\nPERIODO")
    print("Inicio:", fecha_inicio)
    print("Fin:", fecha_fin)
    print("Total de días:", len(fechas))
    df["anio"] = df["fecha UTC"].dt.year
    eventos_anio = df.groupby("anio").size()
    print("\nEVENTOS POR AÑO")
    print(eventos_anio.to_string())
    print("\nÚLTIMOS 20 AÑOS")
    print(eventos_anio[eventos_anio.index >= 2006].to_string())
    validacion_2025 = diario[diario["fecha UTC"].dt.year == 2025].copy()
    prueba_2026 = diario[diario["fecha UTC"].dt.year == 2026].copy()
    print("\nDATOS PARA VALIDACIÓN")
    print("Filas 2025:", len(validacion_2025))
    print("Filas 2026:", len(prueba_2026))
    print("\nRESUMEN DE ACTIVIDAD POR ZONA")
    for zona in zonas:
        datos_zona = train[train["zona"] == zona]["actividad"]
        print(f"\n{zona}")
        print(datos_zona.describe())
    ESTADOS = ["BAJA", "MEDIA", "ALTA"]
    train_markov = diario[
        (diario["fecha UTC"].dt.year >= 2011) & (diario["fecha UTC"].dt.year <= 2024)
    ].copy()

    def calcular_matriz_markov(datos_zona):
        datos_zona = datos_zona.sort_values("fecha UTC").reset_index(drop=True)
        conteos = pd.DataFrame(0, index=ESTADOS, columns=ESTADOS, dtype=int)
        for i in range(len(datos_zona) - 1):
            estado_actual = datos_zona.loc[i, "estado"]
            estado_siguiente = datos_zona.loc[i + 1, "estado"]
            conteos.loc[estado_actual, estado_siguiente] += 1
        probabilidades = conteos.div(conteos.sum(axis=1), axis=0).fillna(0)
        return (conteos, probabilidades)

    matrices_markov = {}
    print("\n" + "=" * 60)
    print("MATRICES DE TRANSICIÓN DE MARKOV")
    print("=" * 60)
    for zona in zonas:
        datos_zona = train_markov[train_markov["zona"] == zona].copy()
        conteos, matriz = calcular_matriz_markov(datos_zona)
        matrices_markov[zona] = matriz
        print(f"\n--- {zona} ---")
        print("\nCONTEOS DE TRANSICIONES")
        print(conteos)
        print("\nMATRIZ DE PROBABILIDADES")
        print(matriz.round(4))
        print("\nMATRIZ EN PORCENTAJE")
        print((matriz * 100).round(2))

    def pronosticar_estado(matriz, estado_actual, dias):
        vector = np.zeros(len(ESTADOS))
        posicion = ESTADOS.index(estado_actual)
        vector[posicion] = 1.0
        matriz_n = np.linalg.matrix_power(matriz.values, dias)
        pronostico = vector @ matriz_n
        return {ESTADOS[i]: pronostico[i] for i in range(len(ESTADOS))}

    ultima_fecha = diario["fecha UTC"].max()
    print("\n" + "=" * 60)
    print("PRONÓSTICO PROBABILÍSTICO")
    print("=" * 60)
    print("\nFecha del último registro:", ultima_fecha)
    for zona in zonas:
        datos_zona = diario[diario["zona"] == zona].sort_values("fecha UTC")
        ultimo = datos_zona.iloc[-1]
        estado_actual = ultimo["estado"]
        matriz = matrices_markov[zona]
        pronostico_1 = pronosticar_estado(matriz, estado_actual, 1)
        pronostico_7 = pronosticar_estado(matriz, estado_actual, 7)
        print(f"\n--- {zona} ---")
        print("Estado actual:", estado_actual)
        print("\nPróximo día:")
        for estado, probabilidad in pronostico_1.items():
            print(f"{estado}: {probabilidad * 100:.2f}%")
        print("\nDentro de 7 días:")
        for estado, probabilidad in pronostico_7.items():
            print(f"{estado}: {probabilidad * 100:.2f}%")
    from sklearn.metrics import accuracy_score, classification_report, confusion_matrix

    print("\n" + "=" * 60)
    print("VALIDACIÓN TEMPORAL - AÑO 2025")
    print("=" * 60)
    for zona in zonas:
        datos_2025 = (
            diario[(diario["zona"] == zona) & (diario["fecha UTC"].dt.year == 2025)]
            .sort_values("fecha UTC")
            .reset_index(drop=True)
        )
        matriz = matrices_markov[zona]
        reales = []
        predichos = []
        for i in range(len(datos_2025) - 1):
            estado_actual = datos_2025.loc[i, "estado"]
            estado_real_manana = datos_2025.loc[i + 1, "estado"]
            probabilidades = matriz.loc[estado_actual]
            estado_predicho = probabilidades.idxmax()
            reales.append(estado_real_manana)
            predichos.append(estado_predicho)
        accuracy = accuracy_score(reales, predichos)
        matriz_confusion = confusion_matrix(reales, predichos, labels=ESTADOS)
        print(f"\n--- {zona} ---")
        print(f"Accuracy: {accuracy * 100:.2f}%")
        print("\nMATRIZ DE CONFUSIÓN")
        print(
            pd.DataFrame(
                matriz_confusion,
                index=["REAL_BAJA", "REAL_MEDIA", "REAL_ALTA"],
                columns=["PRED_BAJA", "PRED_MEDIA", "PRED_ALTA"],
            )
        )
        print("\nMÉTRICAS POR ESTADO")
        print(classification_report(reales, predichos, labels=ESTADOS, zero_division=0))
    print("\n" + "=" * 60)
    print("VALIDACIÓN PROBABILÍSTICA - BRIER SCORE 2025")
    print("=" * 60)
    for zona in zonas:
        datos_2025 = (
            diario[(diario["zona"] == zona) & (diario["fecha UTC"].dt.year == 2025)]
            .sort_values("fecha UTC")
            .reset_index(drop=True)
        )
        matriz = matrices_markov[zona]
        errores = []
        for i in range(len(datos_2025) - 1):
            estado_actual = datos_2025.loc[i, "estado"]
            estado_real = datos_2025.loc[i + 1, "estado"]
            probabilidades = matriz.loc[estado_actual].values
            real = np.zeros(len(ESTADOS))
            real[ESTADOS.index(estado_real)] = 1
            error = np.mean((probabilidades - real) ** 2)
            errores.append(error)
        brier = np.mean(errores)
        print(f"{zona}: Brier Score = {brier:.4f}")
    resultado_web = {
        "fecha": ultima_fecha.strftime("%Y-%m-%d"),
        "modelo": "Cadena de Markov de primer orden",
        "periodo_entrenamiento": "2011-2024",
        "zonas": {},
    }
    for zona in zonas:
        datos_zona = diario[diario["zona"] == zona].sort_values("fecha UTC")
        ultimo = datos_zona.iloc[-1]
        estado_actual = ultimo["estado"]
        matriz = matrices_markov[zona]
        pronostico_1 = pronosticar_estado(matriz, estado_actual, 1)
        pronostico_7 = pronosticar_estado(matriz, estado_actual, 7)
        resultado_web["zonas"][zona] = {
            "estado_actual": estado_actual,
            "1_dia": {
                estado: round(prob * 100, 2) for estado, prob in pronostico_1.items()
            },
            "7_dias": {
                estado: round(prob * 100, 2) for estado, prob in pronostico_7.items()
            },
            "umbral_t1": round(umbrales[zona][0], 4),
            "umbral_t2": round(umbrales[zona][1], 4),
        }
    if metadata:
        resultado_web.update(metadata)
    ruta_json = BASE_DIR / "data" / "pronostico_markov.json"
    ruta_temporal = BASE_DIR / "data" / "pronostico_markov.json.tmp"
    with open(ruta_temporal, "w", encoding="utf-8") as f:
        json.dump(resultado_web, f, indent=4, ensure_ascii=False)
    import time

    for intento in range(20):
        try:
            ruta_temporal.replace(ruta_json)
            break
        except PermissionError:
            if intento == 19:
                raise
            time.sleep(0.05)
    print("\n" + "=" * 60)
    print("ARCHIVO PARA LA WEB GENERADO")
    print("=" * 60)
    print(ruta_json)
    return resultado_web


# Ejecución del módulo

if __name__ == "__main__":
    actualizar_pronostico_markov()
