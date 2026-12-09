// Mapa del pronóstico por zonas


var mp_cache = null;
var mp_horizonte = '1_dia';
var mp_svgCargado = false;
var mp_zonaActiva = null;

 
var mp_intervalo_refresco = null;
var MP_REFRESCO_MS = 600000;

var mp_nombresZona = {
  NORTE: 'NORTE',
  CENTRO: 'CENTRO',
  SUR: 'SUR',
};

 
var ZONAS_DEPARTAMENTOS = {
  NORTE: [
    'PE-TUM', 'PE-PIU', 'PE-LAM', 'PE-CAJ',
    'PE-AMA', 'PE-LAL', 'PE-SAM', 'PE-LOR',
  ],
  CENTRO: [
    'PE-ANC', 'PE-LIM', 'PE-LMA', 'PE-CAL',
    'PE-HUC', 'PE-PAS', 'PE-JUN', 'PE-HUV',
    'PE-UCA',
  ],
  SUR: [
    'PE-ICA', 'PE-AYA', 'PE-APU', 'PE-CUS',
    'PE-ARE', 'PE-MOQ', 'PE-TAC', 'PE-PUN',
    'PE-MDD',
  ],
};


function mp_fmtProb(valor) {
  if (
    valor == null ||
    valor === '' ||
    isNaN(Number(valor))
  ) {
    return '--';
  }

  return (
    Number(valor).toFixed(2) + '%'
  );
}


function mp_estadoIndisponible() {
  mp_cache = null;

  var aviso = document.getElementById(
    'mp-indisponible'
  );

  if (aviso) {
    aviso.removeAttribute('hidden');
  }

  var elementos = [
    'mp-meta',
    'mp-controles',
    'mp-estados',
    'mp-mapa-cuerpo',
    'mp-acciones',
  ];

  elementos.forEach(
    function(id) {
      var elemento = document.getElementById(id);

      if (elemento) {
        elemento.style.display = 'none';
      }
    }
  );
}


function mp_estadoDisponible() {
  var aviso = document.getElementById(
    'mp-indisponible'
  );

  if (aviso) {
    aviso.setAttribute('hidden', '');
  }

  var elementos = [
    'mp-meta',
    'mp-controles',
    'mp-estados',
    'mp-mapa-cuerpo',
    'mp-acciones',
  ];

  elementos.forEach(
    function(id) {
      var elemento = document.getElementById(id);

      if (elemento) {
        elemento.style.display = '';
      }
    }
  );
}


function mp_host() {
  return document.getElementById(
    'mapa-svg-host'
  );
}


// Preparación del mapa de Perú
function mp_prepararMapa() {
  var host = mp_host();

  if (!host) {
    return;
  }

  var svg = host.querySelector('svg');

  if (!svg) {
    return;
  }

  svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');

  
  var anchoSvg = parseFloat(svg.getAttribute('width'));
  var altoSvg = parseFloat(svg.getAttribute('height'));

  if (!isNaN(anchoSvg) && !isNaN(altoSvg)) {
    svg.setAttribute(
      'viewBox',
      '0 0 ' + anchoSvg + ' ' + altoSvg
    );
  }

  svg.removeAttribute('width');
  svg.removeAttribute('height');
  svg.style.display = 'block';

  if (!mp_svgCargado) {
    host.addEventListener('mouseover', function(e) {
      var objetivo = e.target.closest
        ? e.target.closest('path[data-zona]')
        : null;

      if (objetivo) {
        mp_mostrarTooltip(objetivo);
      }
    });

    host.addEventListener('mousemove', mp_moverTooltip);

    host.addEventListener('mouseout', function(e) {
      var objetivo = e.target.closest
        ? e.target.closest('path[data-zona]')
        : null;

      if (objetivo) {
        mp_ocultarTooltip();
      }
    });

    host.addEventListener('click', function(e) {
      var objetivo = e.target.closest
        ? e.target.closest('path[data-zona]')
        : null;

      if (!objetivo) {
        return;
      }

      var zona = objetivo.getAttribute('data-zona');

      mp_zonaActiva = (
        mp_zonaActiva === zona
          ? null
          : zona
      );

      mp_pintarZonaActiva();
    });

    host.addEventListener('focusin', function(e) {
      var objetivo = e.target.closest
        ? e.target.closest('path[data-zona]')
        : null;

      if (objetivo) {
        mp_mostrarTooltip(objetivo);
      }
    });

    host.addEventListener('focusout', function(e) {
      var objetivo = e.target.closest
        ? e.target.closest('path[data-zona]')
        : null;

      if (objetivo) {
        mp_ocultarTooltip();
      }
    });

    mp_svgCargado = true;
  }

  Object.keys(ZONAS_DEPARTAMENTOS).forEach(
    function(zona) {
      var clase = 'mp-zona-' + zona.toLowerCase();

      ZONAS_DEPARTAMENTOS[zona].forEach(
        function(id) {
          var path = host.querySelector(
            'path#' + id
          );

          if (!path) {
            return;
          }

          var nombre = path.getAttribute('title') || id;

          path.setAttribute('data-zona', zona);
          path.setAttribute('data-depto', nombre);
          path.classList.add(
            'mp-departamento',
            clase
          );
          path.setAttribute('role', 'button');
          path.setAttribute('tabindex', '0');
          path.setAttribute(
            'aria-label',
            nombre + ' · ' + zona
          );
        }
      );
    }
  );

  var lago = host.querySelector('path#PE-LKT');

  if (lago) {
    lago.classList.add('mp-lago');
  }

  mp_pintarZonaActiva();
}


function mp_departamentoDeZona(zona, id) {
  var host = mp_host();

  if (!host) {
    return null;
  }

  return host.querySelector(
    'path#' + id
  );
}


function mp_textoAltaDeZona(zona) {
  if (
    !mp_cache ||
    !mp_cache.zonas
  ) {
    return '--';
  }

  var probs = (
    mp_cache.zonas[zona] || {}
  )[mp_horizonte] || {};

  return mp_fmtProb(probs['ALTA']);
}


// Presentación de probabilidades por zona
function mp_actualizarPorcentajes(zonas, horizonteKey) {

  Object.keys(zonas).forEach(
    function(nombre) {
      var probs = (
        zonas[nombre] || {}
      )[horizonteKey] || {};

      var textoAlta = mp_fmtProb(
        probs['ALTA']
      );

      var niveles = ['BAJA', 'MEDIA', 'ALTA'];

      niveles.forEach(
        function(nivel) {
          var idNivel = nivel.toLowerCase();

          var etiqueta = document.getElementById(
            'mp-zona-' + idNivel + '-' + nombre
          );

          if (etiqueta) {
            etiqueta.textContent = mp_fmtProb(
              probs[nivel]
            );
          }

          var barra = document.getElementById(
            'mp-barra-' + idNivel + '-' + nombre
          );

          if (barra) {
            var v = Number(probs[nivel]);
            var porc = isNaN(v)
              ? 0
              : Math.min(100, Math.max(0, v));

            barra.style.width = porc.toFixed(2) + '%';
          }
        }
      );

      if (!mp_svgCargado) {
        return;
      }

      (ZONAS_DEPARTAMENTOS[nombre] || []).forEach(
        function(id) {
          var path = mp_departamentoDeZona(
            nombre,
            id
          );

          if (!path) {
            return;
          }

          var titulo = path.querySelector('title');

          if (titulo) {
            titulo.textContent = (
              (path.getAttribute('data-depto') || id) +
              ' · ' + nombre +
              ' · Probabilidad de actividad ALTA: ' +
              textoAlta
            );
          }

          path.setAttribute(
            'aria-label',
            (path.getAttribute('data-depto') || id) +
            ' · ' + nombre +
            ' · ALTA ' + textoAlta
          );
        }
      );
    }
  );
}


function mp_aplicarIntensidad(zonas, horizonteKey) {

  if (!mp_svgCargado) {
    return;
  }

  var valores = [];

  Object.keys(zonas).forEach(
    function(nombre) {
      var probs = (
        zonas[nombre] || {}
      )[horizonteKey] || {};

      var v = Number(probs['ALTA']);

      if (!isNaN(v)) {
        valores.push(v);
      }
    }
  );

  if (valores.length === 0) {
    return;
  }

  var min = Math.min.apply(null, valores);
  var max = Math.max.apply(null, valores);
  var rango = (max - min) || 1;

  Object.keys(ZONAS_DEPARTAMENTOS).forEach(
    function(nombre) {
      var probs = (
        zonas[nombre] || {}
      )[horizonteKey] || {};

      var v = Number(probs['ALTA']);

      var t = isNaN(v)
        ? 0
        : (v - min) / rango;

      
      var intensidad = (
        0.12 + t * 0.6
      ).toFixed(3);

      ZONAS_DEPARTAMENTOS[nombre].forEach(
        function(id) {
          var path = mp_departamentoDeZona(
            nombre,
            id
          );

          if (path) {
            path.style.setProperty(
              '--intensidad',
              intensidad
            );
          }
        }
      );
    }
  );
}


function mp_actualizarEstados(zonas) {

  var nombres = Object.keys(zonas);

  nombres.forEach(
    function(nombre) {
      var chip = document.getElementById(
        'mp-estado-' + nombre
      );

      if (!chip) {
        return;
      }

      var estado = (
        zonas[nombre] || {}
      ).estado_actual || '--';

      chip.textContent = (
        nombre + ' -- Estado actual ' + estado
      );
    }
  );
}


function mp_mostrarTooltip(path) {
  var tooltip = document.getElementById(
    'mp-tooltip'
  );

  if (!tooltip) {
    return;
  }

  var depto = path.getAttribute('data-depto') || path.id;
  var zona = path.getAttribute('data-zona');

  tooltip.innerHTML = '<strong>' + depto + '</strong>';

  if (zona) {
    tooltip.innerHTML += (
      '<br><span>' +
      mp_nombresZona[zona] +
      ' &mdash; ALTA ' +
      mp_textoAltaDeZona(zona) +
      '</span>'
    );
  }

  tooltip.removeAttribute('hidden');
}


function mp_ocultarTooltip() {
  var tooltip = document.getElementById(
    'mp-tooltip'
  );

  if (tooltip) {
    tooltip.setAttribute('hidden', '');
  }
}


function mp_moverTooltip(e) {
  var tooltip = document.getElementById(
    'mp-tooltip'
  );

  if (
    !tooltip ||
    tooltip.hasAttribute('hidden')
  ) {
    return;
  }

  var pad = 14;
  var left = e.clientX + pad;
  var top = e.clientY + pad;
  var rect = tooltip.getBoundingClientRect();

  if (left + rect.width > window.innerWidth - 8) {
    left = e.clientX - rect.width - pad;
  }

  if (top + rect.height > window.innerHeight - 8) {
    top = window.innerHeight - rect.height - 8;
  }

  tooltip.style.left = left + 'px';
  tooltip.style.top = top + 'px';
}


function mp_pintarZonaActiva() {
  var host = mp_host();

  if (!host) {
    return;
  }

  Object.keys(ZONAS_DEPARTAMENTOS).forEach(
    function(zona) {
      ZONAS_DEPARTAMENTOS[zona].forEach(
        function(id) {
          var path = mp_departamentoDeZona(
            zona,
            id
          );

          if (path) {
            path.classList.toggle(
              'zona-activa',
              mp_zonaActiva === zona
            );
          }
        }
      );

      var fila = document.querySelector(
        '[data-zona-panel="' + zona + '"]'
      );

      if (fila) {
        fila.classList.toggle(
          'activa',
          mp_zonaActiva === zona
        );
      }
    }
  );
}


function mp_render() {
  if (!mp_cache) {
    return;
  }

  var zonas = mp_cache.zonas || {};

  var horizonteEtiqueta = (
    mp_horizonte === '7_dias'
      ? 'Dentro de 7 días'
      : 'Día siguiente'
  );

  var badge = document.getElementById(
    'mp-horizonte'
  );

  if (badge) {
    badge.textContent = horizonteEtiqueta;
  }

  mp_actualizarPorcentajes(
    zonas,
    mp_horizonte
  );

  mp_aplicarIntensidad(
    zonas,
    mp_horizonte
  );

  mp_actualizarEstados(zonas);
}


// Carga del mapa y de los datos
function mp_cargarMapa() {

  if (typeof PERU_SVG_URL === 'undefined') {
    mp_estadoIndisponible();
    return;
  }

  fetch(PERU_SVG_URL)
    .then(function(response) {
      if (!response.ok) {
        throw new Error(
          'Error HTTP ' + response.status
        );
      }

      return response.text();
    })
    .then(function(html) {
      var host = mp_host();

      if (!host) {
        return;
      }

      host.innerHTML = html;

      mp_prepararMapa();

      if (mp_cache) {
        mp_render();
      }
    })
    .catch(function(error) {
      console.error(
        'Error cargando el mapa ' +
        PERU_SVG_URL + ':',
        error
      );

      mp_estadoIndisponible();
    });
}


function mp_cargar() {

  
  var fecha = document.getElementById(
    'mp-fecha'
  );

  if (!fecha) {
    return;
  }

  mp_estadoDisponible();

  fetch('/api/pronostico-markov')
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
        !data.datos ||
        !data.datos.zonas
      ) {
        mp_estadoIndisponible();
        return;
      }

      mp_cache = data.datos;

      document.getElementById('mp-fecha').textContent =
        data.datos.fecha || '--';

      document.getElementById('mp-modelo').textContent =
        data.datos.modelo || '--';

      document.getElementById('mp-periodo').textContent =
        data.datos.periodo_entrenamiento || '--';

      mp_render();

      
      mp_iniciar_refresco_periodico();
    })
    .catch(function(error) {
      console.error(
        'Error consultando ' +
        '/api/pronostico-markov:',
        error
      );

      mp_estadoIndisponible();
    });
}


function mp_refrescar_datos() {

  fetch('/api/pronostico-markov', { cache: 'no-store' })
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
        !data.datos ||
        !data.datos.zonas
      ) {
        throw new Error('Datos no disponibles');
      }

      
      mp_cache = data.datos;

      var fecha = document.getElementById(
        'mp-fecha'
      );

      var modelo = document.getElementById(
        'mp-modelo'
      );

      var periodo = document.getElementById(
        'mp-periodo'
      );

      if (fecha) {
        fecha.textContent = data.datos.fecha || '--';
      }

      if (modelo) {
        modelo.textContent = data.datos.modelo || '--';
      }

      if (periodo) {
        periodo.textContent = (
          data.datos.periodo_entrenamiento || '--'
        );
      }

      
      mp_render();
    })
    .catch(function(error) {
      console.warn(
        'Refresco del pronostico fallido; se ' +
        'conservan los datos anteriores.',
        error
      );
    });
}


// Actualización periódica del pronóstico
function mp_iniciar_refresco_periodico() {

  if (mp_intervalo_refresco !== null) {
    return;
  }

  mp_intervalo_refresco = setInterval(
    mp_refrescar_datos,
    MP_REFRESCO_MS
  );
}


function mp_init() {

  var botones = document.querySelectorAll(
    '.btn-pronostico'
  );

  var fecha = document.getElementById(
    'mp-fecha'
  );

  if (!botones.length || !fecha) {
    return;
  }

  botones.forEach(
    function(boton) {
      boton.addEventListener(
        'click',
        function() {
          var horizonte = this.getAttribute(
            'data-horizonte'
          );

          if (!horizonte) {
            return;
          }

          mp_horizonte = horizonte;

          botones.forEach(
            function(otro) {
              otro.classList.toggle(
                'activo',
                otro === boton
              );
            }
          );

          mp_render();
        }
      );
    }
  );

  mp_cargar();
  mp_cargarMapa();
}


document.addEventListener(
  'DOMContentLoaded',
  function() {
    mp_init();
  }
);