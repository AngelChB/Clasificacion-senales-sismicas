// Carga de archivos y visualización del pronóstico
document.addEventListener('DOMContentLoaded', function() {
  initDropZone();
  initFileInput();
  initRemoveFile();
  initFormSubmit();
  initPronosticoMarkov();
});


// Carga de archivos
function initDropZone() {
  var dropZone = document.getElementById('drop-zone');

  if (!dropZone) {
    return;
  }

  ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(function(eventName) {
    dropZone.addEventListener(eventName, preventDefaults, false);
    document.body.addEventListener(eventName, preventDefaults, false);
  });

  ['dragenter', 'dragover'].forEach(function(eventName) {
    dropZone.addEventListener(
      eventName,
      function() {
        dropZone.classList.add('drag-over');
      },
      false
    );
  });

  ['dragleave', 'drop'].forEach(function(eventName) {
    dropZone.addEventListener(
      eventName,
      function() {
        dropZone.classList.remove('drag-over');
      },
      false
    );
  });

  dropZone.addEventListener(
    'drop',
    function(e) {
      var dt = e.dataTransfer;
      var files = dt.files;
      var fileInput = document.getElementById('archivo');

      if (files.length && fileInput) {
        fileInput.files = files;
        handleFileSelect(files[0]);
      }
    },
    false
  );
}


function preventDefaults(e) {
  e.preventDefault();
  e.stopPropagation();
}


function initFileInput() {
  var fileInput = document.getElementById('archivo');

  if (!fileInput) {
    return;
  }

  fileInput.addEventListener('change', function() {
    if (this.files.length) {
      handleFileSelect(this.files[0]);
    }
  });
}


function handleFileSelect(file) {
  var dropZone = document.getElementById('drop-zone');
  var fileSelected = document.getElementById('file-selected');
  var fileName = document.getElementById('file-name');
  var submitBtn = document.getElementById('submit-btn');

  var dropZoneContent = dropZone
    ? dropZone.querySelector('.drop-zone-content')
    : null;

  if (!file) {
    return;
  }

  var allowedExtensions = [
    '.npy',
    '.txt'
  ];

  var fileNameLower = file.name.toLowerCase();

  var valid = allowedExtensions.some(function(ext) {
    return fileNameLower.endsWith(ext);
  });

  if (!valid) {
    alert(
      'Formato no permitido. Use un TXT del IGP o un NPY preparado.'
    );

    clearFileSelection();
    return;
  }

  if (dropZone) {
    dropZone.classList.add('has-file');
  }

  if (dropZoneContent) {
    dropZoneContent.style.display = 'none';
  }

  if (fileSelected) {
    fileSelected.classList.remove('d-none');
  }

  if (fileName) {
    fileName.textContent = file.name;
  }

  if (submitBtn) {
    submitBtn.disabled = false;
  }
}


function initRemoveFile() {
  var removeBtn = document.getElementById('remove-file');

  if (!removeBtn) {
    return;
  }

  removeBtn.addEventListener('click', function(e) {
    e.preventDefault();
    e.stopPropagation();
    clearFileSelection();
  });
}


function clearFileSelection() {
  var dropZone =
    document.getElementById(
      'drop-zone'
    );

  var fileSelected =
    document.getElementById(
      'file-selected'
    );

  var fileInput =
    document.getElementById(
      'archivo'
    );

  var submitBtn =
    document.getElementById(
      'submit-btn'
    );

  var dropZoneContent =
    dropZone
      ? dropZone.querySelector(
          '.drop-zone-content'
        )
      : null;


  if (dropZone) {
    dropZone.classList.remove(
      'has-file'
    );
  }


  if (dropZoneContent) {
    dropZoneContent.style.display =
      'block';
  }


  if (fileSelected) {
    fileSelected.classList.add(
      'd-none'
    );
  }


  if (fileInput) {
    fileInput.value = '';
  }


  if (submitBtn) {
    submitBtn.disabled = true;
  }
}


// Envío del archivo para su análisis
function initFormSubmit() {
  var form =
    document.getElementById(
      'analyze-form'
    );

  if (!form) {
    return;
  }


  form.addEventListener(
    'submit',
    function(e) {
      var fileInput =
        document.getElementById(
          'archivo'
        );

      var submitBtn =
        document.getElementById(
          'submit-btn'
        );


      if (
        !fileInput ||
        !fileInput.files.length
      ) {
        e.preventDefault();

        alert(
          'Por favor seleccione un archivo'
        );

        return;
      }


      if (submitBtn) {
        submitBtn.disabled = true;

        submitBtn.innerHTML = `
          <span
            class="spinner-border spinner-border-sm me-2"
            role="status"
            aria-hidden="true"
          ></span>
          Analizando...
        `;
      }
    }
  );
}


var pronosticoCache = null;
var pronosticoHorizonte = '1_dia';


// Presentación del pronóstico de Markov
function fmtProbMarkov(valor) {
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


function _pronosticoIndisponible() {
  pronosticoCache = null;

  var aviso = document.getElementById(
    'pronostico-indisponible'
  );

  if (aviso) {
    aviso.removeAttribute('hidden');
  }

  var meta = document.getElementById(
    'pronostico-meta'
  );

  if (meta) {
    meta.style.display = 'none';
  }

  var controles = document.querySelector(
    '.pronostico-controles'
  );

  if (controles) {
    controles.style.display = 'none';
  }

  var cuerpo = document.querySelector(
    '.pronostico-cuerpo'
  );

  if (cuerpo) {
    cuerpo.style.display = 'none';
  }

  var mapaCuerpo = document.getElementById(
    'pronostico-mapa-cuerpo'
  );

  if (mapaCuerpo) {
    mapaCuerpo.style.display = 'none';
  }

  var nota = document.querySelector(
    '.pronostico-nota'
  );

  if (nota) {
    nota.style.display = 'none';
  }
}


function _pronosticoDisponible() {
  var aviso = document.getElementById(
    'pronostico-indisponible'
  );

  if (aviso) {
    aviso.setAttribute('hidden', '');
  }

  var meta = document.getElementById(
    'pronostico-meta'
  );

  if (meta) {
    meta.style.display = '';
  }

  var controles = document.querySelector(
    '.pronostico-controles'
  );

  if (controles) {
    controles.style.display = '';
  }

  var cuerpo = document.querySelector(
    '.pronostico-cuerpo'
  );

  if (cuerpo) {
    cuerpo.style.display = '';
  }

  var mapaCuerpo = document.getElementById(
    'pronostico-mapa-cuerpo'
  );

  if (mapaCuerpo) {
    mapaCuerpo.style.display = '';
  }

  var nota = document.querySelector(
    '.pronostico-nota'
  );

  if (nota) {
    nota.style.display = '';
  }
}


function _htmlPronosticoBarra(nivel, valor) {
  var ancho = 0;
  var texto = fmtProbMarkov(valor);

  if (
    valor != null &&
    !isNaN(Number(valor))
  ) {
    ancho = Math.max(
      0,
      Math.min(100, Number(valor))
    );
  }

  var claseNivel = String(nivel).toLowerCase();

  return (
    '<div class="pronostico-barra ' +
      claseNivel +
    '">' +
      '<div class="pronostico-barra-cab">' +
        '<span class="pronostico-barra-label">' +
          nivel +
        '</span>' +
        '<span class="pronostico-barra-valor">' +
          texto +
        '</span>' +
      '</div>' +
      '<div class="pronostico-track">' +
        '<div class="pronostico-fill ' +
          claseNivel +
        '" style="width:' +
          ancho +
        '%"></div>' +
      '</div>' +
    '</div>'
  );
}


function _htmlPronosticoTarjeta(nombre, zona, horizonteKey) {
  var estado = zona.estado_actual || '--';
  var probs = zona[horizonteKey] || {};

  var niveles = ['BAJA', 'MEDIA', 'ALTA'];

  var barras = niveles.map(
    function(nivel) {
      return _htmlPronosticoBarra(
        nivel,
        probs[nivel]
      );
    }
  ).join('');

  return (
    '<article class="pronostico-tarjeta" ' +
      'id="tarjeta-' +
        nombre +
      '" data-zona="' +
        nombre +
      '">' +
      '<div class="pronostico-tarjeta-cab">' +
        '<span class="pronostico-zona-nombre">' +
          nombre +
        '</span>' +
        '<span class="pronostico-estado-chip">' +
          'Estado actual ' +
          estado +
        '</span>' +
      '</div>' +
      '<div class="pronostico-barras">' +
        barras +
      '</div>' +
    '</article>'
  );
}


function _htmlPronosticoZonaMapa(nombre, zona, horizonteKey) {
  var probs = zona[horizonteKey] || {};
  var textoAlta = fmtProbMarkov(probs['ALTA']);

  return (
    '<button type="button" class="peru-zona" ' +
      'data-zona="' +
        nombre +
      '" title="Probabilidad de actividad ALTA: ' +
        textoAlta +
      '">' +
      '<span class="peru-zona-nombre">' +
        nombre +
      '</span>' +
      '<span class="peru-zona-alta">' +
        'ALTA ' +
        textoAlta +
      '</span>' +
    '</button>'
  );
}


function _aplicarIntensidadMapa(zonas, horizonteKey) {
  var regiones = document.querySelectorAll(
    '.peru-region'
  );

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

  regiones.forEach(
    function(region) {
      var nombre = region.getAttribute(
        'data-zona'
      );

      var probs = (
        zonas[nombre] || {}
      )[horizonteKey] || {};

      var v = Number(probs['ALTA']);

      var t = isNaN(v)
        ? 0
        : (v - min) / rango;

      
      region.style.setProperty(
        '--intensidad',
        (0.12 + t * 0.6).toFixed(3)
      );
    }
  );
}


function _actualizarPorcentajesMapa(zonas, horizonteKey) {

  Object.keys(zonas).forEach(
    function(nombre) {
      var probs = (
        zonas[nombre] || {}
      )[horizonteKey] || {};

      var textoAlta = fmtProbMarkov(
        probs['ALTA']
      );

      var etiqueta = document.getElementById(
        'mapa-alta-' + nombre
      );

      if (etiqueta) {
        etiqueta.textContent = 'ALTA ' + textoAlta;
      }

      var region = document.getElementById(
        'mapa-' + nombre
      );

      var titulo = region
        ? region.querySelector('title')
        : null;

      if (titulo) {
        titulo.textContent = (
          nombre +
          ' - Probabilidad de actividad ALTA: ' +
          textoAlta
        );
      }
    }
  );
}


function _limpiarSeleccionZona() {
  document.querySelectorAll(
    '.peru-region.seleccionada'
  ).forEach(
    function(zona) {
      zona.classList.remove(
        'seleccionada'
      );
    }
  );

  document.querySelectorAll(
    '.pronostico-tarjeta.resaltada'
  ).forEach(
    function(tarjeta) {
      tarjeta.classList.remove(
        'resaltada'
      );
    }
  );
}


function seleccionarZonaPronostico(nombre) {
  if (!nombre) {
    return;
  }

  _limpiarSeleccionZona();

  var zona = document.querySelector(
    '.peru-region[data-zona="' +
      nombre +
    '"]'
  );

  if (zona) {
    zona.classList.add('seleccionada');
  }

  var tarjeta = document.getElementById(
    'tarjeta-' + nombre
  );

  if (tarjeta) {
    tarjeta.classList.add('resaltada');
  }
}


function _inicializarSeleccionZona() {
  document.querySelectorAll(
    '.pronostico-tarjeta'
  ).forEach(
    function(tarjeta) {
      tarjeta.addEventListener(
        'click',
        function() {
          seleccionarZonaPronostico(
            this.getAttribute('data-zona')
          );
        }
      );
    }
  );
}


function _vincularSeleccionMapa() {
  document.querySelectorAll(
    '.peru-region'
  ).forEach(
    function(region) {
      region.addEventListener(
        'click',
        function() {
          seleccionarZonaPronostico(
            this.getAttribute('data-zona')
          );
        }
      );

      region.addEventListener(
        'keydown',
        function(e) {
          if (
            e.key === 'Enter' ||
            e.key === ' '
          ) {
            e.preventDefault();

            seleccionarZonaPronostico(
              this.getAttribute('data-zona')
            );
          }
        }
      );
    }
  );
}


function renderPronostico() {
  if (!pronosticoCache) {
    return;
  }

  var zonas = pronosticoCache.zonas || {};
  var nombres = Object.keys(zonas);

  var horizonteEtiqueta = (
    pronosticoHorizonte === '7_dias'
      ? 'Dentro de 7 días'
      : 'Día siguiente'
  );

  var badge = document.getElementById(
    'pronostico-horizonte'
  );

  if (badge) {
    badge.textContent = horizonteEtiqueta;
  }

  var mapaDiv = document.getElementById(
    'peru-mapa'
  );

  if (mapaDiv) {
    

    _actualizarPorcentajesMapa(
      zonas,
      pronosticoHorizonte
    );

    _aplicarIntensidadMapa(
      zonas,
      pronosticoHorizonte
    );
  }

  var tarjetasDiv = document.getElementById(
    'pronostico-tarjetas'
  );

  if (tarjetasDiv) {
    tarjetasDiv.innerHTML = nombres.map(
      function(nombre) {
        return _htmlPronosticoTarjeta(
          nombre,
          zonas[nombre],
          pronosticoHorizonte
        );
      }
    ).join('');
  }

  _inicializarSeleccionZona();
}


// Consulta y actualización del pronóstico
function cargarPronosticoMarkov() {

  var tarjetas = document.getElementById(
    'pronostico-tarjetas'
  );

  
  if (!tarjetas) {
    return;
  }

  _pronosticoDisponible();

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
        _pronosticoIndisponible();
        return;
      }

      pronosticoCache = data.datos;

      document.getElementById('pronostico-fecha').textContent =
        data.datos.fecha || '--';

      document.getElementById('pronostico-modelo').textContent =
        data.datos.modelo || '--';

      document.getElementById('pronostico-periodo').textContent =
        data.datos.periodo_entrenamiento || '--';

      renderPronostico();
    })
    .catch(function(error) {
      console.error(
        'Error consultando ' +
        '/api/pronostico-markov:',
        error
      );

      _pronosticoIndisponible();
    });
}


function initPronosticoMarkov() {

  var botones = document.querySelectorAll(
    '.btn-pronostico'
  );

  if (!botones.length) {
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

          pronosticoHorizonte = horizonte;

          botones.forEach(
            function(otro) {
              otro.classList.toggle(
                'activo',
                otro === boton
              );
            }
          );

          renderPronostico();
        }
      );
    }
  );

  _vincularSeleccionMapa();

  cargarPronosticoMarkov();
}