/* Dashboard Web Bfish: alertas en tiempo real por WebSocket con respaldo HTTP. */
(function () {
  "use strict";

  const cfg = window.BFISH;
  const $ = (id) => document.getElementById(id);
  const NOMBRE_TIPO = { "Hematoma": "Hematoma", "Espina": "Espina o agalla", "Anomalia de corte": "Anomalía de corte", "Descoloracion": "Descoloración" };

  let socket = null;
  let pollingTimer = null;
  let reconexionTimer = null;
  let ultimaAlertaId = 0;
  let alertaTimer = null;
  let umbralMerma = 2.0;

  // ------------------------------------------------------------ conteo del turno
  function actualizarStats(stats) {
    if (!stats) return;
    $("kpi-total").textContent = stats.total;
    $("kpi-conformes").textContent = stats.conformes;
    $("kpi-defectuosos").textContent = stats.defectuosos;
    $("seg-conformes").style.flexGrow = stats.total ? stats.conformes : 1;
    $("seg-defectuosos").style.flexGrow = stats.defectuosos;
    umbralMerma = stats.umbral_merma;
    if (stats.por_clase) pintarBarras(stats.por_clase);
  }

  // Barras horizontales de un solo color, ordenadas de mayor a menor.
  function pintarBarras(porClase) {
    const lista = $("barras-defectos");
    const filas = Object.entries(porClase).sort((a, b) => b[1] - a[1] || (NOMBRE_TIPO[a[0]] || a[0]).localeCompare(NOMBRE_TIPO[b[0]] || b[0]));
    const maximo = Math.max(1, ...filas.map(([, n]) => n));
    lista.replaceChildren(...filas.map(([clase, n]) => {
      const li = document.createElement("li");
      li.dataset.clase = clase;
      const nombre = document.createElement("span");
      nombre.className = "barra-nombre";
      nombre.textContent = NOMBRE_TIPO[clase] || clase;
      const pista = document.createElement("span");
      pista.className = "barra-pista";
      const relleno = document.createElement("span");
      relleno.className = "barra-relleno";
      relleno.style.width = (n * 100 / maximo) + "%";
      pista.append(relleno);
      const valor = document.createElement("span");
      valor.className = "barra-valor";
      valor.textContent = n;
      li.append(nombre, pista, valor);
      return li;
    }));
  }

  // ------------------------------------------- estado de la línea e indicadores
  function pintarPanel(panel) {
    if (!panel) return;
    const banda = $("estado-linea");
    if (panel.estado) {
      banda.className = `estado-linea estado-linea--${panel.estado.nivel}`;
      $("estado-titulo").textContent = panel.estado.titulo;
      $("estado-detalle").textContent = panel.estado.detalle;
    }
    const contenedor = $("tarjetas");
    (panel.tarjetas || []).forEach((t) => {
      let tarjeta = contenedor.querySelector(`[data-clave="${t.clave}"]`);
      if (!tarjeta) {
        tarjeta = $("plantilla-tarjeta").content.querySelector(".kpi").cloneNode(true);
        tarjeta.dataset.clave = t.clave;
        contenedor.append(tarjeta);
      }
      tarjeta.className = `kpi kpi--${t.estado}`;
      tarjeta.querySelectorAll("[data-campo]").forEach((el) => { el.textContent = t[el.dataset.campo] ?? ""; });
      tarjeta.querySelector(".kpi-relleno").style.width = t.barra + "%";
      tarjeta.querySelector(".kpi-marca").style.left = t.marca + "%";
    });
    const vacio = $("sin-tarjetas");
    if (vacio) vacio.classList.toggle("d-none", (panel.tarjetas || []).length > 0);
  }

  function actualizarTurno(data) {
    const caja = $("estado-turno");
    if (!caja) return;
    caja.replaceChildren();
    const nombre = document.createElement("strong");
    if (data.turno && data.turno.activo) {
      const inicio = new Date(data.turno.fecha_inicio);
      nombre.textContent = data.turno.nombre_turno;
      const detalle = document.createElement("span");
      detalle.textContent = `Abierto a las ${inicio.toLocaleTimeString("es-CL", { hour: "2-digit", minute: "2-digit" })} por ${data.turno.responsable}`;
      const duracion = document.createElement("span");
      duracion.className = "estado-duracion";
      duracion.id = "estado-duracion";
      caja.dataset.inicio = data.turno.fecha_inicio;
      caja.append(nombre, detalle, duracion);
      pintarDuracion();
    } else {
      nombre.textContent = "Sin turno";
      delete caja.dataset.inicio;
      caja.append(nombre);
    }
  }

  function pintarDuracion() {
    const caja = $("estado-turno");
    const destino = $("estado-duracion");
    if (!caja || !destino || !caja.dataset.inicio) return;
    const minutos = Math.max(0, Math.floor((Date.now() - Date.parse(caja.dataset.inicio)) / 60000));
    const h = Math.floor(minutos / 60);
    destino.textContent = h ? `En curso hace ${h} h ${minutos % 60} min` : `En curso hace ${minutos} min`;
  }
  pintarDuracion();
  setInterval(pintarDuracion, 30000);

  function agregarAlerta(a) {
    if (!a || !a.id_alerta) return;
    ultimaAlertaId = Math.max(ultimaAlertaId, a.id_alerta);
    const lista = $("lista-alertas");
    const li = document.createElement("li");
    const critica = a.tipo_alerta === "Merma Critica" || a.tipo_alerta === "Falla de Camara";
    li.className = "alerta-item" + (critica ? " alerta-item--critica" : a.tipo_alerta === "Ajuste de Umbral" ? " alerta-item--auditoria" : "");
    const sinAlertas = $("sin-alertas");
    if (sinAlertas) sinAlertas.remove();
    const hora = new Date(a.timestamp_alerta).toLocaleTimeString("es-CL");
    const nombres = { "Defecto Unitario": "Defecto detectado", "Merma Critica": "Merma crítica",
      "Ajuste de Umbral": "Umbral ajustado", "Falla de Camara": "Cámara desconectada" };
    const valor = a.tipo_alerta === "Defecto Unitario" ? `confianza ${(a.umbral_disparado * 100).toFixed(0)} %`
      : a.tipo_alerta === "Merma Critica" ? `${a.umbral_disparado} %` : a.tipo_alerta === "Ajuste de Umbral" ? `nuevo valor ${a.umbral_disparado}` : "";
    const texto = document.createElement("span");
    texto.textContent = valor ? `${nombres[a.tipo_alerta] || a.tipo_alerta}, ${valor}` : (nombres[a.tipo_alerta] || a.tipo_alerta);
    const cuando = document.createElement("span");
    cuando.className = "cuando";
    cuando.textContent = hora;
    li.append(texto, cuando);
    lista.prepend(li);
    while (lista.children.length > 25) lista.removeChild(lista.lastChild);
    $("contador-alertas").textContent = `${lista.children.length} más recientes`;
  }

  // ------------------------------------------------- alerta visual de retiro
  const NOMBRE_DEFECTO = { "Hematoma": "hematoma", "Espina": "espina o agalla", "Anomalia de corte": "anomalía de corte", "Descoloracion": "descoloración" };
  const ETIQUETA_DEFECTO = { "Hematoma": "Hematoma", "Espina": "Espina", "Anomalia de corte": "Anomalía de corte", "Descoloracion": "Descoloración" };
  const VENTANA_ALERTA_MS = 15000;  // un defecto más antiguo ya no se anuncia como retiro pendiente
  let alertaActual = null;
  let ocultarTimer = null;

  function mostrarAlertaRetiro(ev) {
    const panel = $("panel-alerta");
    const ahora = Date.now();
    const latencia = ev.ts_captura_ms ? Math.max(0, ahora - ev.ts_captura_ms) : null;
    const pieza = ev.track_id != null ? `Pieza #${ev.track_id}` : "Pieza";
    const confianza = `confianza ${(ev.confianza_yolo * 100).toFixed(0)} %`;
    $("alerta-detalle").textContent = `${pieza}: ${NOMBRE_DEFECTO[ev.clase_defecto] || ev.clase_defecto}, ${confianza}`;
    const foto = $("alerta-foto");
    if (ev.evidencia_url) {
      $("alerta-evidencia").src = ev.evidencia_url;
      foto.dataset.src = ev.evidencia_url;
      foto.hidden = false;
    } else {
      foto.hidden = true;
    }
    alertaActual = { id_filete: ev.id_filete, tsRender: null };
    const boton = $("alerta-confirmar");
    boton.disabled = false;
    boton.textContent = "Pieza retirada";
    panel.classList.remove("d-none", "alerta-retiro--vencida");
    $("visor").classList.add("en-alerta");

    // Ventana de retiro: tránsito cámara→operario menos la latencia del sistema.
    const disponible = Math.max(0, cfg.transitoMs - (latencia || 0));
    const fin = ahora + disponible;
    clearInterval(alertaTimer);
    const pintar = () => {
      const resta = Math.max(0, fin - Date.now());
      $("alerta-tiempo").textContent = resta > 0 ? (resta / 1000).toFixed(1) + " s" : "0 s";
      $("alerta-tiempo-texto").textContent = resta > 0 ? "para el retiro" : "ventana cumplida";
      $("alerta-barra").style.width = (disponible ? (resta / disponible) * 100 : 0) + "%";
      if (resta <= 0) {
        clearInterval(alertaTimer);
        panel.classList.add("alerta-retiro--vencida");
      }
    };
    pintar();
    alertaTimer = setInterval(pintar, 100);
    // Sin confirmación, la alerta se retira de la pantalla y la pieza queda
    // pendiente en la galería de evidencias.
    clearTimeout(ocultarTimer);
    ocultarTimer = setTimeout(ocultarAlerta, Math.max(disponible + 7000, 9000));

    requestAnimationFrame(() => {
      const tsRender = Date.now();
      if (alertaActual && alertaActual.id_filete === ev.id_filete) alertaActual.tsRender = tsRender;
      // Una alerta repetida al conectar la pantalla no mide la latencia del sistema.
      if (latencia != null && ev.medirLatencia !== false) {
        const total = Math.round(tsRender - ev.ts_captura_ms);
        const badge = $("estado-latencia");
        badge.textContent = `Latencia ${total} ms`;
        badge.className = "chip " + (total < 1000 ? "chip--ok" : "chip--alerta");
        reportarLatencia(ev, tsRender);
      }
    });
  }

  function ocultarAlerta() {
    clearInterval(alertaTimer);
    clearTimeout(ocultarTimer);
    $("panel-alerta").classList.add("d-none");
    $("visor").classList.remove("en-alerta");
    alertaActual = null;
  }

  function confirmarRetiro(idFilete, tsRender) {
    const reaccion = tsRender ? Date.now() - tsRender : null;
    return fetch(cfg.retiroUrl, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": cfg.csrf },
      body: JSON.stringify({ id_filete: idFilete, tiempo_reaccion_ms: reaccion }),
    }).then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then((datos) => marcarRetirada(datos.id_filete, datos.tiempo_reaccion_ms));
  }

  $("alerta-confirmar").addEventListener("click", () => {
    if (!alertaActual) return;
    const boton = $("alerta-confirmar");
    boton.disabled = true;
    boton.textContent = "Registrando…";
    confirmarRetiro(alertaActual.id_filete, alertaActual.tsRender).catch(() => {
      boton.disabled = false;
      boton.textContent = "Reintentar";
    });
  });

  function marcarRetirada(idFilete, reaccionMs) {
    if (alertaActual && alertaActual.id_filete === idFilete) ocultarAlerta();
    const item = document.querySelector(`#galeria [data-id="${idFilete}"]`);
    if (!item) return;
    item.classList.add("pieza--retirada");
    item.querySelector(".estado-retiro").textContent = reaccionMs != null ? `Retirada en ${Math.round(reaccionMs)} ms` : "Retirada";
  }

  // ------------------------------------------------- galería de evidencias
  function agregarEvidencia(f) {
    if (!f || !f.id_filete) return;
    const galeria = $("galeria");
    if (galeria.querySelector(`[data-id="${f.id_filete}"]`)) return;
    const li = document.createElement("li");
    li.className = "pieza" + (f.retirado ? " pieza--retirada" : "");
    li.dataset.id = f.id_filete;
    li.dataset.ts = f.timestamp_captura || new Date().toISOString();
    let foto;
    if (f.evidencia_url) {
      foto = document.createElement("button");
      foto.type = "button";
      foto.className = "pieza-foto";
      foto.dataset.src = f.evidencia_url;
      foto.setAttribute("aria-label", "Ver la evidencia en grande");
      const img = document.createElement("img");
      img.src = f.evidencia_url;
      img.alt = `Filete con ${NOMBRE_DEFECTO[f.clase_defecto] || f.clase_defecto}`;
      foto.append(img);
    } else {
      foto = document.createElement("div");
      foto.className = "pieza-foto pieza-foto--vacia";
      foto.textContent = "Sin imagen";
    }
    const datos = document.createElement("div");
    datos.className = "pieza-datos";
    const clase = document.createElement("strong");
    clase.textContent = ETIQUETA_DEFECTO[f.clase_defecto] || f.clase_defecto;
    const conf = document.createElement("span");
    conf.className = "texto-2";
    conf.textContent = ` ${(f.confianza_yolo * 100).toFixed(0)} %`;
    const cuando = document.createElement("span");
    cuando.className = "cuando";
    cuando.textContent = new Date(f.timestamp_captura || Date.now()).toLocaleTimeString("es-CL");
    const estado = document.createElement("span");
    estado.className = "estado-retiro";
    if (f.retirado) {
      estado.textContent = "Retirada";
    } else {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "btn-texto confirmar-retiro";
      b.textContent = "Confirmar retiro";
      estado.append(b);
    }
    datos.append(clase, conf, cuando, estado);
    li.append(foto, datos);
    // Orden de más reciente a más antiguo, aunque lleguen desordenadas.
    const ts = Date.parse(li.dataset.ts);
    const siguiente = [...galeria.children].find((x) => Date.parse(x.dataset.ts) < ts);
    galeria.insertBefore(li, siguiente || null);
    while (galeria.children.length > 8) galeria.removeChild(galeria.lastChild);
    $("sin-evidencias").classList.add("d-none");
  }

  $("galeria").addEventListener("click", (e) => {
    const foto = e.target.closest(".pieza-foto[data-src]");
    if (foto) { abrirLupa(foto.dataset.src); return; }
    const boton = e.target.closest(".confirmar-retiro");
    if (boton) {
      boton.disabled = true;
      confirmarRetiro(boton.closest(".pieza").dataset.id, null).catch(() => { boton.disabled = false; });
    }
  });
  $("alerta-foto").addEventListener("click", () => abrirLupa($("alerta-foto").dataset.src));

  function abrirLupa(src) {
    const lupa = $("lupa");
    if (!src || !lupa || typeof lupa.showModal !== "function") { if (src) window.open(src, "_blank"); return; }
    $("lupa-img").src = src;
    lupa.showModal();
  }

  // Alertas de defecto que llegan por consulta (respaldo) o al conectar.
  function defectoDesdeAlerta(a, enVivo) {
    const f = a.filete;
    if (!f) return;
    agregarEvidencia(f);
    const ts = Date.parse(f.timestamp_captura);
    if (!f.retirado && ts && Date.now() - ts < VENTANA_ALERTA_MS) {
      mostrarAlertaRetiro({ id_filete: f.id_filete, clase_defecto: f.clase_defecto, confianza_yolo: f.confianza_yolo,
        ts_captura_ms: ts, evidencia_url: f.evidencia_url, track_id: null, medirLatencia: enVivo });
    }
  }

  function reportarLatencia(ev, tsRender) {
    const datos = { accion: "latencia", id_filete: ev.id_filete, ts_captura_ms: ev.ts_captura_ms, ts_render_ms: tsRender };
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify(datos));
    } else {
      fetch(cfg.latenciaUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": cfg.csrf },
        body: JSON.stringify(datos),
      }).catch(() => {});
    }
  }

  let ultimoLatidoMotor = 0;
  // Si el motor deja de enviar latidos (cada 2 s) se avisa en la franja de estado.
  setInterval(() => {
    if (!socket || socket.readyState !== WebSocket.OPEN || !ultimoLatidoMotor) return;
    if (Date.now() - ultimoLatidoMotor > 8000) {
      const cam = $("estado-camara");
      cam.textContent = "Motor de visión sin respuesta";
      cam.className = "chip chip--alerta";
      $("estado-fps").textContent = "— FPS";
    }
  }, 2000);

  function actualizarMotor(ev) {
    ultimoLatidoMotor = Date.now();
    const cam = $("estado-camara");
    const estados = {
      conectada: ["Cámara conectada", "chip--ok"],
      conectando: ["Conectando cámara", "chip--aviso"],
    };
    const [texto, clase] = estados[ev.camara] || ["Cámara desconectada", "chip--alerta"];
    const origen = (ev.fuente || "").startsWith("webcam") ? "webcam" : (ev.fuente || "").startsWith("red:") ? "teléfono" : "";
    cam.textContent = origen ? `${texto} (${origen})` : texto;
    cam.title = ev.fuente || "";
    cam.className = "chip " + clase;
    if (ev.fps != null) $("estado-fps").textContent = `${Number(ev.fps).toFixed(1)} FPS`;
  }

  function procesarEvento(ev) {
    switch (ev.evento) {
      case "estado_inicial":
      case "estado_polling":
        actualizarTurno(ev);
        actualizarStats(ev.stats);
        pintarPanel(ev.panel);
        if (ev.config) {
          $("umbral-confianza").textContent = ev.config.umbral_confianza;
        }
        (ev.alertas || []).slice().reverse().forEach((a) => {
          if (a.id_alerta <= ultimaAlertaId) return;
          agregarAlerta(a);
          if (a.tipo_alerta === "Defecto Unitario") defectoDesdeAlerta(a, ev.evento === "estado_polling");
        });
        break;
      case "filete":
        actualizarStats(ev.stats);
        pintarPanel(ev.panel);
        break;
      case "defecto":
        actualizarStats(ev.stats);
        pintarPanel(ev.panel);
        agregarEvidencia(ev);
        mostrarAlertaRetiro(ev);
        agregarAlerta({ id_alerta: ev.id_alerta, tipo_alerta: "Defecto Unitario", umbral_disparado: ev.confianza_yolo, timestamp_alerta: new Date().toISOString() });
        break;
      case "retiro":
        marcarRetirada(ev.id_filete, ev.tiempo_reaccion_ms);
        pintarPanel(ev.panel);
        break;
      case "merma_critica":
        agregarAlerta(ev);
        $("merma-detalle").textContent = `la tasa del turno llegó a ${ev.umbral_disparado} % (umbral ${umbralMerma} %).`;
        $("panel-merma").classList.remove("d-none");
        if (cfg.esSupervisor) setTimeout(() => window.location.reload(), 4000);
        break;
      case "medida_correctiva":
        $("panel-merma").classList.add("d-none");
        break;
      case "turno":
        actualizarTurno(ev);
        actualizarStats(ev.stats);
        pintarPanel(ev.panel);
        if (cfg.esSupervisor) setTimeout(() => window.location.reload(), 800);
        break;
      case "configuracion":
        $("umbral-confianza").textContent = ev.umbral_confianza;
        umbralMerma = ev.umbral_merma;
        break;
      case "estado_motor":
        actualizarMotor(ev);
        break;
      default:
        break;
    }
  }

  // ---------------------------------------------- canal WebSocket + polling
  function estadoCanal(texto, clase) {
    const badge = $("estado-canal");
    badge.textContent = texto;
    badge.className = "chip " + clase;
  }

  function iniciarPolling() {
    if (pollingTimer) return;
    estadoCanal("Respaldo por consulta cada 1 s", "chip--aviso");
    pollingTimer = setInterval(() => {
      fetch(`${cfg.estadoUrl}?desde_alerta=${ultimaAlertaId}`, { credentials: "same-origin" })
        .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
        .then(procesarEvento)
        .catch(() => estadoCanal("Sin conexión con el servidor", "chip--alerta"));
    }, cfg.pollingMs);
  }

  function detenerPolling() {
    clearInterval(pollingTimer);
    pollingTimer = null;
  }

  function conectar() {
    const protocolo = window.location.protocol === "https:" ? "wss" : "ws";
    socket = new WebSocket(`${protocolo}://${window.location.host}${cfg.wsPath}`);
    socket.onopen = () => {
      detenerPolling();
      estadoCanal("Tiempo real", "chip--ok");
    };
    socket.onmessage = (msg) => {
      try { procesarEvento(JSON.parse(msg.data)); } catch (e) { console.error(e); }
    };
    socket.onclose = () => {
      iniciarPolling();
      clearTimeout(reconexionTimer);
      reconexionTimer = setTimeout(conectar, 5000);
    };
    socket.onerror = () => socket.close();
  }

  // Reintenta la imagen del streaming si se cortó la señal.
  const stream = $("stream");
  setInterval(() => {
    if (stream.classList.contains("sin-senal")) {
      stream.classList.remove("sin-senal");
      stream.src = stream.src.split("?")[0] + "?t=" + Date.now();
    }
  }, 3000);

  // Mantiene viva la sesión mientras la pantalla de monitoreo esté abierta
  // (el WebSocket no renueva la cookie de sesión de Django).
  setInterval(() => { fetch(cfg.estadoUrl, { credentials: "same-origin" }).catch(() => {}); }, 4 * 60 * 1000);

  conectar();
})();
