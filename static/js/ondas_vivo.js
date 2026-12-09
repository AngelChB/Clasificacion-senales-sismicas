// Selección de región y carga del visor oficial
(() => {
  'use strict';
  const region = document.getElementById('region');
  const estacion = document.getElementById('estacion');
  let visor = document.getElementById('visor');
  const opciones = Array.from(estacion.options).map(op => ({codigo:op.value, region:op.dataset.region, texto:op.textContent}));
  function mostrar() {
    const actual = opciones.find(op => op.codigo === estacion.value);
    if (!actual) return;
    document.getElementById('titulo-estacion').textContent = actual.texto;
    const nuevoVisor = visor.cloneNode(false);
    nuevoVisor.title = 'Ondas de ' + actual.region + ', estación AM.' + actual.codigo;
    nuevoVisor.src = 'https://dataview.raspberryshake.org/#/embed/AM/' + actual.codigo + '/00/EHZ';
    visor.replaceWith(nuevoVisor);
    visor = nuevoVisor;
    document.getElementById('abrir-proveedor').href = 'https://dataview.raspberryshake.org/#/AM/' + actual.codigo + '/00/EHZ?streaming=on';
  }
  region.addEventListener('change', () => {
    const anterior = estacion.value;
    estacion.replaceChildren();
    opciones.filter(op => !region.value || op.region === region.value).forEach(op => {
      const option = new Option(op.texto, op.codigo);
      estacion.add(option);
    });
    if (Array.from(estacion.options).some(op => op.value === anterior)) estacion.value = anterior;
    mostrar();
  });
  estacion.addEventListener('change', mostrar);
  document.getElementById('recargar').addEventListener('click', mostrar);
})();
