// Actualización manual del catálogo IGP
 
document.addEventListener('DOMContentLoaded', function () {
  const boton = document.getElementById('actualizar-pronostico');
  const estado = document.getElementById('estado-actualizacion-pronostico');
  if (!boton || !estado) return;
  let timer, ultimaRevision;
  function refrescarVista() {
    if (typeof cargarPronosticoMarkov === 'function') cargarPronosticoMarkov();
    if (typeof mp_refrescar_datos === 'function') mp_refrescar_datos();
  }
  async function consultar() {
    clearTimeout(timer);
    try {
      const r = await fetch('/api/pronostico-markov', {cache:'no-store'});
      if (!r.ok) throw Error('No se pudo consultar la actualización.');
      const d = await r.json(), a = d.actualizacion || {};
      boton.disabled = !!a.ejecutando;
      let mensaje = a.ejecutando ? 'Actualizando desde el IGP…' :
        (a.estado === 'error' ? a.mensaje :
          (a.datos_al_dia ? 'Catálogo sincronizado hasta el último día completo UTC.' : 'El catálogo necesita actualizarse.'));
      if (a.actualizado_utc) mensaje += ' Última actualización: ' +
        new Date(a.actualizado_utc).toLocaleString('es-PE', {timeZone:'America/Lima'}) + ' (Perú).';
      estado.textContent = mensaje;
      estado.style.color = a.estado === 'error' || (!a.ejecutando && !a.datos_al_dia) ? '#e0b04f' : '';
      const revision = d.datos && d.datos.actualizado_utc;
      if (revision && revision !== ultimaRevision) {
        ultimaRevision = revision;
        refrescarVista();
      }
      const alcance = document.getElementById('alcance-pronostico');
      if (alcance && d.datos) {
        const f = d.datos;
        alcance.textContent = f.fecha_pronostico_1_dia_utc ?
          'Fecha base: '+f.fecha_base_utc+' UTC. Día siguiente: '+f.fecha_pronostico_1_dia_utc+
          ' UTC. Estado dentro de 7 días: '+f.fecha_pronostico_7_dias_utc+' UTC. Fuente reciente: IGP/CENSIS.' :
          'Se conserva el pronóstico anterior hasta completar la actualización.';
      }
      timer = setTimeout(consultar, a.ejecutando ? 2500 : 60000);
    } catch (e) {
      estado.textContent = e.message + ' Los valores visibles pueden estar desactualizados.';
      boton.disabled = false;
      timer = setTimeout(consultar,15000);
    }
  }
  boton.addEventListener('click', async function () {
    boton.disabled = true;
    estado.textContent = 'Solicitando actualización al IGP…';
    try {
      const r = await fetch('/api/pronostico-markov/actualizar', {method:'POST'});
      if (!r.ok && r.status !== 409) throw Error('No se pudo iniciar la actualización.');
      await consultar();
    } catch(e) { estado.textContent=e.message;boton.disabled=false; }
  });
  consultar();
});
