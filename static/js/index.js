// Portada: estado de las estaciones, historial y último evento.
// ESTACIONES_RED y NOMBRES_ESTACIONES las define index.html antes de cargar este archivo.

function _setEstadoChip(id, texto, clase) {

    var elemento = document.getElementById(id);

    if (!elemento) {
        return;
    }

    elemento.textContent = texto;

    elemento.classList.remove(
        'estado-ruido',
        'estado-posible',
        'estado-confirmado'
    );

    if (clase) {
        elemento.classList.add(clase);
    }
}


function fmtValor(valor) {
    if (
        valor == null ||
        valor === ''
    ) {
        return '--';
    }

    return Number(valor).toFixed(2);
}


function fmtProb(valor) {
    if (
        valor == null ||
        valor === ''
    ) {
        return '--';
    }

    return (
        Number(valor) * 100
    ).toFixed(2) + '%';
}


function fmtFechaUtc(valor) {

    if (
        valor == null ||
        valor === ''
    ) {
        return '--';
    }

    var texto = String(valor);


    if (texto.indexOf('T') !== -1) {

        texto = (
            texto.replace('Z', '').replace('T', ' ')
        );

        var base = texto.split('.')[0];

        return (
            base.length >= 19
                ? base.slice(0, 19)
                : base
        );
    }


    return texto;
}


function _renderUltimoEventoSinDatos() {

    document.getElementById('evento-estacion').textContent =
        '--';

    document.getElementById('evento-estacion-badge').textContent =
        '--';

    document.getElementById('evento-registro').textContent =
        '--';

    document.getElementById('evento-fecha').textContent =
        '--';

    document.getElementById('evento-ventana').textContent =
        '--';

    _setEstadoChip(
        'picker-estado',
        'ESPERANDO DATOS',
        'estado-posible'
    );

    document.getElementById('picker-p').textContent =
        '--';

    document.getElementById('picker-prob-p').textContent =
        '--';

    document.getElementById('picker-s').textContent =
        '--';

    document.getElementById('picker-prob-s').textContent =
        '--';

    document.getElementById('picker-sp').textContent =
        '--';

    document.getElementById('picker-tiempo-p').textContent =
        '--';

    document.getElementById('picker-tiempo-s').textContent =
        '--';

}


function cargarUltimoEvento() {

    var seccion = document.getElementById(
        'evento-estacion'
    );


    if (!seccion) {
        return;
    }


    fetch('/api/ultimo-evento-multiestacion')
        .then(function(response) {
            if (!response.ok) {
                throw new Error(
                    'Error HTTP ' + response.status
                );
            }

            return response.json();
        })
        .then(function(data) {

            if (!data.available) {

                _renderUltimoEventoSinDatos();
                return;
            }


            var idEstacion = (
                data.id_estacion || '--'
            );

            document.getElementById('evento-estacion').textContent =
                nombreEstacion(idEstacion) + ' (' + idEstacion + ')';

            document.getElementById('evento-estacion-badge').textContent =
                idEstacion;

            document.getElementById('evento-registro').textContent =
                (data.id_registro != null)
                    ? '#' + data.id_registro
                    : '--';

            document.getElementById('evento-fecha').textContent =
                fmtFechaUtc(
                    data.tiempo_confirmacion
                );

            var inicioVentana = fmtFechaUtc(
                data.inicio_utc
            );

            var finVentana = fmtFechaUtc(
                data.fin_utc
            );

            document.getElementById('evento-ventana').textContent =
                (
                    inicioVentana === '--' &&
                    finVentana === '--'
                )
                    ? '--'
                    : inicioVentana + ' → ' + finVentana;


            var picker = data.picker || {};

            var pickerValido = picker.valido;

            _setEstadoChip(
                'picker-estado',
                pickerValido
                    ? 'VÁLIDO'
                    : 'NO VÁLIDO',
                pickerValido
                    ? 'estado-confirmado'
                    : 'estado-ruido'
            );

            document.getElementById('picker-p').textContent =
                (pickerValido && picker.p_segundos != null)
                    ? fmtValor(
                        picker.p_segundos
                    ) + ' s'
                    : '--';

            document.getElementById('picker-prob-p').textContent =
                fmtProb(
                    picker.prob_p
                );

            document.getElementById('picker-s').textContent =
                (pickerValido && picker.s_segundos != null)
                    ? fmtValor(
                        picker.s_segundos
                    ) + ' s'
                    : '--';

            document.getElementById('picker-prob-s').textContent =
                fmtProb(
                    picker.prob_s
                );

            document.getElementById('picker-sp').textContent =
                (pickerValido && picker.sp_segundos != null)
                    ? fmtValor(
                        picker.sp_segundos
                    ) + ' s'
                    : '--';

            document.getElementById('picker-tiempo-p').textContent =
                fmtFechaUtc(
                    picker.tiempo_p_utc
                );

            document.getElementById('picker-tiempo-s').textContent =
                fmtFechaUtc(
                    picker.tiempo_s_utc
                );

        })
        .catch(function(error) {
            console.error(
                'Error consultando ' +
                '/api/ultimo-evento-multiestacion:',
                error
            );

            _renderUltimoEventoSinDatos();
        });
}


function fmtEstadoClase(clasificacion) {

    if (!clasificacion) {
        return '';
    }

    var texto = String(
        clasificacion
    ).toUpperCase();

    if (texto.indexOf('CONFIRMADO') !== -1) {
        return 'estado-confirmado';
    }

    if (texto.indexOf('POSIBLE') !== -1) {
        return 'estado-posible';
    }

    if (texto.indexOf('RUIDO') !== -1) {
        return 'estado-ruido';
    }

    return '';
}


function fmtFechaISO(valor) {

    if (
        valor == null ||
        valor === ''
    ) {
        return '--';
    }

    var texto = String(
        valor
    ).replace('Z', '').replace('T', ' ');

    return texto.slice(0, 19) || '--';
}


function fmtBuffers(buffer) {

    if (
        buffer == null ||
        typeof buffer !== 'object'
    ) {
        return 'Sin datos';
    }

    var canales = Object.keys(buffer);

    if (canales.length === 0) {
        return 'Sin datos';
    }

    var lineas = canales.map(function(canal) {

        var duracion = buffer[canal];

        if (
            duracion == null ||
            isNaN(Number(duracion))
        ) {
            return canal + ': --';
        }

        return (
            canal + ': ' +
            Number(duracion).toFixed(2) + ' s'
        );
    });

    return lineas.join('<br>');
}

function nombreEstacion(id) {
    return NOMBRES_ESTACIONES[id] || id || '--';
}

function escaparNombreEstacion(texto) {
    var elemento = document.createElement('span');
    elemento.textContent = texto || '--';
    return elemento.innerHTML;
}

function htmlNombreEstacion(id) {
    return '<span class="multi-identidad">' +
        '<strong class="multi-nombre">' + escaparNombreEstacion(nombreEstacion(id)) + '</strong>' +
        '<span class="multi-id">' + escaparNombreEstacion(id) + '</span></span>';
}


function _htmlTarjetaEstacion(id, datos) {

    var probSismo = '--';
    var probRuido = '--';
    var clasificacion = null;
    var confirmacion = '--';
    var eventosConfirmados = '--';
    var ultimoFin = '--';
    var buffers = 'Sin datos';

    if (datos) {

        if (datos.prob_sismo != null) {
            probSismo = fmtProb(datos.prob_sismo);
        }

        if (datos.prob_ruido != null) {
            probRuido = fmtProb(datos.prob_ruido);
        }

        clasificacion = datos.clasificacion || null;

        if (datos.consecutivas != null) {
            confirmacion = (
                datos.consecutivas + ' / 3'
            );
        }

        if (datos.eventos_confirmados != null) {
            eventosConfirmados = (
                datos.eventos_confirmados
            );
        }

        if (datos.ultimo_fin) {
            ultimoFin = fmtFechaISO(
                datos.ultimo_fin
            );
        }

        if (
            datos.buffer != null &&
            Object.keys(datos.buffer).length > 0
        ) {
            buffers = fmtBuffers(
                datos.buffer
            );
        }
    }

    var recepcion = datos ? datos.estado_recepcion : 'ESPERANDO DATOS';
    var recientes = !!(datos && datos.clasificacion_actual);
    if (!recientes) {
        clasificacion = null;
        probSismo = '--';
        probRuido = '--';
        confirmacion = '--';
    }
    var estadoTexto = (
        clasificacion || recepcion || 'ESPERANDO DATOS'
    );

    var claseChip = 'estado-posible';

    if (clasificacion) {
        claseChip = fmtEstadoClase(
            clasificacion
        );
    }

    return (
        '<article class="multi-tarjeta">' +

            '<div class="multi-tarjeta-cabecera">' +

                htmlNombreEstacion(id) +

                '<span class="multi-chip ' +
                    claseChip +
                '">' +
                    estadoTexto +
                '</span>' +

            '</div>' +

            '<div class="multi-meta">' +
                (datos && datos.pais ? datos.pais + ' · ' : '') +
                (datos && datos.validacion ? datos.validacion : '') + '</div>' +
            '<div class="multi-recepcion" ' +
                'title="Recepción reciente: todos los canales en 45 s. Datos actuales: hasta 90 s de antigüedad.">' +
                (recepcion || 'ESPERANDO DATOS') +
                (datos && datos.antiguedad_datos_seg != null
                    ? ' · Antigüedad máxima: ' + Number(datos.antiguedad_datos_seg).toFixed(0) + ' s'
                    : '') +
                (datos && datos.canales_faltantes && datos.canales_faltantes.length
                    ? ' · Faltan: ' + datos.canales_faltantes.join(', ') : '') +
                (datos && datos.canales_sin_recepcion && datos.canales_sin_recepcion.length
                    ? ' · Sin recepción: ' + datos.canales_sin_recepcion.join(', ') : '') +
            '</div>' +

            '<div class="multi-grid-campos">' +

                '<div class="multi-campo">' +
                    '<span class="multi-label">' +
                        'Prob. Sismo' +
                    '</span>' +
                    '<span class="multi-valor multi-valor-sismo">' +
                        probSismo +
                    '</span>' +
                '</div>' +

                '<div class="multi-campo">' +
                    '<span class="multi-label">' +
                        'Prob. Ruido' +
                    '</span>' +
                    '<span class="multi-valor multi-valor-ruido">' +
                        probRuido +
                    '</span>' +
                '</div>' +

                '<div class="multi-campo">' +
                    '<span class="multi-label">' +
                        'Confirmación' +
                    '</span>' +
                    '<span class="multi-valor">' +
                        confirmacion +
                    '</span>' +
                '</div>' +

                '<div class="multi-campo">' +
                    '<span class="multi-label">' +
                        'Eventos confirmados' +
                    '</span>' +
                    '<span class="multi-valor">' +
                        eventosConfirmados +
                    '</span>' +
                '</div>' +

                '<div class="multi-campo multi-campo-buffers">' +
                    '<span class="multi-label">' +
                        'Último dato UTC' +
                    '</span>' +
                    '<span class="multi-valor multi-valor-fecha">' +
                        ultimoFin +
                    '</span>' +
                '</div>' +

                '<div class="multi-campo multi-campo-buffers">' +
                    '<span class="multi-label">' +
                        'Buffers' +
                    '</span>' +
                    '<span class="multi-valor multi-valor-fecha">' +
                        buffers +
                    '</span>' +
                '</div>' +

            '</div>' +

        '</article>'
    );
}


function _renderRedMultiestacion(
    estaciones,
    modoEspera
) {

    var contenedor = document.getElementById(
        'red-multiestacion'
    );

    if (!contenedor) {
        return;
    }

    var html = ESTACIONES_RED.map(
        function(id) {

            if (modoEspera) {

                return _htmlTarjetaEstacion(
                    id,
                    null
                );
            }

            return _htmlTarjetaEstacion(
                id,
                (estaciones || {})[id]
            );
        }
    ).join('');

    contenedor.innerHTML = html;
}


function actualizarEstadoMultiestacion() {

    var contenedor = document.getElementById(
        'red-multiestacion'
    );


    if (!contenedor) {
        return;
    }

    var estadoEspera = function() {

        _renderRedMultiestacion(
            null,
            true
        );
    };

    fetch('/api/estado-multiestacion')
        .then(function(response) {
            if (!response.ok) {
                throw new Error(
                    'Error HTTP ' + response.status
                );
            }

            return response.json();
        })
        .then(function(data) {

            if (!data.available) {
                estadoEspera();
                return;
            }

            _renderRedMultiestacion(
                data.estaciones,
                false
            );
        })
        .catch(function(error) {
            console.error(
                'Error consultando ' +
                '/api/estado-multiestacion:',
                error
            );

            estadoEspera();
        });
}


function fmtFechaHistorial(fechaUtc) {

    if (
        fechaUtc == null ||
        fechaUtc === ''
    ) {
        return '--';
    }

    var texto = String(
        fechaUtc
    ).replace('Z', '').replace('T', ' ');


    var base = texto.split('.')[0];

    return (
        base.length >= 19
            ? base.slice(0, 19)
            : base
    );
}


function _htmlFilaHistorial(fila) {

    var probSismo = '--';
    var probRuido = '--';
    var confirmacion = '--';

    if (fila.prob_sismo != null) {
        probSismo = fmtProb(fila.prob_sismo);
    }

    if (fila.prob_ruido != null) {
        probRuido = fmtProb(fila.prob_ruido);
    }

    var clasificacion = (
        fila.clasificacion || ''
    );

    if (fila.consecutivas != null) {
        confirmacion = (
            fila.consecutivas + '/3'
        );
    }

    var claseEstado = '';

    if (clasificacion) {
        claseEstado = fmtEstadoClase(
            clasificacion
        );
    }

    return (
        '<tr>' +

            '<td>' +
                fmtFechaHistorial(
                    fila.fecha_utc
                ) +
            '</td>' +

            '<td>' +
                htmlNombreEstacion(fila.id_estacion) +
            '</td>' +

            '<td>' +
                probSismo +
            '</td>' +

            '<td>' +
                probRuido +
            '</td>' +

            '<td>' +
                '<span class="' +
                    claseEstado +
                '">' +
                    (clasificacion || '--') +
                '</span>' +
            '</td>' +

            '<td>' +
                confirmacion +
            '</td>' +

        '</tr>'
    );
}


function actualizarHistorialMultiestacion() {

    var tbody = document.getElementById(
        'historial-body'
    );


    if (!tbody) {
        return;
    }

    var sinDatos = function(mensaje) {

        tbody.innerHTML =
            '<tr>' +
                '<td colspan="6">' +
                    mensaje +
                '</td>' +
            '</tr>';
    };

    fetch('/api/historial-multiestacion')
        .then(function(response) {
            if (!response.ok) {
                throw new Error(
                    'Error HTTP ' + response.status
                );
            }

            return response.json();
        })
        .then(function(data) {

            if (
                !data.available ||
                !data.historial ||
                data.historial.length === 0
            ) {
                sinDatos(
                    'Sin historial multiestación disponible'
                );
                return;
            }


            var filas = (
                data.historial.slice(0, 10)
            );

            tbody.innerHTML = filas.map(
                _htmlFilaHistorial
            ).join('');
        })
        .catch(function(error) {
            console.error(
                'Error consultando ' +
                '/api/historial-multiestacion:',
                error
            );

            sinDatos(
                'Sin historial multiestación disponible'
            );
        });
}


document.addEventListener(
    'DOMContentLoaded',
    function() {
        cargarUltimoEvento();

        actualizarEstadoMultiestacion();
        actualizarHistorialMultiestacion();

        setInterval(
            function() {
                cargarUltimoEvento();

                actualizarEstadoMultiestacion();
                actualizarHistorialMultiestacion();
            },
            5000
        );
    }
);
