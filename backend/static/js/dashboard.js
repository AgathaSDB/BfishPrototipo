/* Dashboard Web Bfish: alertas en tiempo real por WebSocket con respaldo HTTP. */
(function () {
  "use strict";

  const cfg = window.BFISH;
  const $ = (id) => document.getElementById(id);
  const CLASES = ["Hematoma", "Espina", "Anomalia de corte", "Descoloracion"];
  const ETIQUETAS = ["Hematoma", "Espina / agalla", "Anomalía de corte", "Descoloración"];

  let socket = null;
  let pollingTimer = null;
  let reconexionTimer = null;
  let ultimaAlertaId = 0;
  let alertaTimer = null;
  let umbralMerma = parseFloat($("umbral-merma").textContent) || 2.0;

  // ------------------------------------------------------------------ gráfico
  let datosIniciales = {};
  try { datosIniciales = JSON.parse($("datos-clases").textContent) || {}; } catch (e) { datosIniciales = {}; }
  const grafico = window.Chart ? new Chart($("grafico-clases"), {
    type: "bar",
    data: {
      labels: ETIQUETAS,
      datasets: [{
        data: CLASES.map((c) => datosIniciales[c] || 0),
        backgroundColor: ["#e74c3c", "#f1c40f", "#9b59b6", "#e67e22"],
        borderRadius: 4,
      }],
    },
    options: {
      indexAxis: "y",
      animation: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { beginAtZero: true, ticks: { precision: 0, color: "#ccc" }, grid: { color: "#333" } },
        y: { ticks: { color: "#eee" }, grid: { display: false } },
      },
    },
  }) : null;

  // ------------------------------------------------------------ actualización
  function actualizarStats(stats) {
    if (!stats) return;
    $("kpi-total").textContent = stats.total;
    $("kpi-defectuosos").textContent = stats.defectuosos;
    $("kpi-merma").textContent = stats.tasa_merma.toFixed(2) + "%";
    umbralMerma = stats.umbral_merma;
    $("umbral-merma").textContent = umbralMerma;
    const proporcion = Math.min(100, (stats.tasa_merma / (umbralMerma * 2)) * 100);
    const barra = $("barra-merma");
    barra.style.width = proporcion + "%";
    barra.className = "progress-bar " + (stats.tasa_merma > umbralMerma ? "bg-danger" : stats.tasa_merma > umbralMerma * 0.75 ? "bg-warning" : "bg-success");
    if (grafico && stats.por_clase) {
      grafico.data.datasets[0].data = CLASES.map((c) => stats.por_clase[c] || 0);
      grafico.update();
    }
  }

  function actualizarTurno(data) {
    const badge = $("estado-turno");
    if (data.turno && data.turno.activo) {
      badge.textContent = `Turno #${data.turno.id_turno} · ${data.turno.nombre_turno}`;
      badge.className = "badge fs-6 text-bg-success";
    } else {
      badge.textContent = "Sin turno abierto";
      badge.className = "badge fs-6 text-bg-secondary";
    }
  }

  function agregarAlerta(a) {
    if (!a || !a.id_alerta) return;
    ultimaAlertaId = Math.max(ultimaAlertaId, a.id_alerta);
    const lista = $("lista-alertas");
    const li = document.createElement("li");
    const critica = a.tipo_alerta === "Merma Critica" || a.tipo_alerta === "Falla de Camara";
    li.className = "list-group-item d-flex justify-content-between " + (critica ? "list-group-item-danger" : "");
    const hora = new Date(a.timestamp_alerta).toLocaleTimeString("es-CL");
    const valor = a.tipo_alerta === "Defecto Unitario" ? `conf. ${(a.umbral_disparado * 100).toFixed(0)}%`
      : a.tipo_alerta === "Merma Critica" ? `${a.umbral_disparado}%` : a.umbral_disparado;
    li.innerHTML = `<span>${a.tipo_alerta}</span><span class="text-secondary small">${valor} · ${hora}</span>`;
    lista.prepend(li);
    while (lista.children.length > 25) lista.removeChild(lista.lastChild);
    $("contador-alertas").textContent = `última #${ultimaAlertaId}`;
  }

  function mostrarAlertaRetiro(ev) {
    const panel = $("panel-alerta");
    const ahora = Date.now();
    const latencia = ev.ts_captura_ms ? ahora - ev.ts_captura_ms : null;
    const pieza = ev.track_id != null ? `Pieza #${ev.track_id}` : "Pieza";
    $("alerta-detalle").textContent = `${pieza} · ${ev.clase_defecto} · confianza ${(ev.confianza_yolo * 100).toFixed(0)}%`;
    panel.classList.remove("d-none");
    panel.classList.remove("parpadeo");
    void panel.offsetWidth; // reinicia la animación
    panel.classList.add("parpadeo");

    // Ventana de retiro: tránsito cámara→operario menos la latencia del sistema.
    const disponible = Math.max(0, cfg.transitoMs - (latencia || 0));
    const fin = ahora + disponible;
    clearInterval(alertaTimer);
    alertaTimer = setInterval(() => {
      const resta = Math.max(0, fin - Date.now());
      $("alerta-tiempo").textContent = (resta / 1000).toFixed(1) + " s";
      $("alerta-barra").style.width = (disponible ? (resta / disponible) * 100 : 0) + "%";
      if (resta <= 0) {
        clearInterval(alertaTimer);
        setTimeout(() => panel.classList.add("d-none"), 1500);
      }
    }, 100);

    if (latencia != null) {
      requestAnimationFrame(() => {
        const tsRender = Date.now();
        const total = tsRender - ev.ts_captura_ms;
        const badge = $("estado-latencia");
        badge.textContent = `Latencia: ${total} ms`;
        badge.className = "badge fs-6 border " + (total < 1000 ? "text-bg-success" : "text-bg-danger");
        reportarLatencia(ev, tsRender);
      });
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

  function actualizarMotor(ev) {
    const cam = $("estado-camara");
    const conectada = ev.camara === "conectada";
    cam.textContent = `Cámara: ${conectada ? "conectada" : "DESCONECTADA"}${ev.fuente ? " (" + ev.fuente + ")" : ""}`;
    cam.className = "badge fs-6 " + (conectada ? "text-bg-success" : "text-bg-danger");
    if (ev.fps != null) $("estado-fps").textContent = `FPS: ${Number(ev.fps).toFixed(1)}`;
  }

  function procesarEvento(ev) {
    switch (ev.evento) {
      case "estado_inicial":
      case "estado_polling":
        actualizarTurno(ev);
        actualizarStats(ev.stats);
        if (ev.config) {
          $("umbral-confianza").textContent = ev.config.umbral_confianza;
        }
        (ev.alertas || []).slice().reverse().forEach((a) => { if (a.id_alerta > ultimaAlertaId) agregarAlerta(a); });
        break;
      case "filete":
        actualizarStats(ev.stats);
        break;
      case "defecto":
        actualizarStats(ev.stats);
        mostrarAlertaRetiro(ev);
        agregarAlerta({ id_alerta: ev.id_alerta, tipo_alerta: "Defecto Unitario", umbral_disparado: ev.confianza_yolo, timestamp_alerta: new Date().toISOString() });
        break;
      case "merma_critica":
        agregarAlerta(ev);
        $("merma-detalle").textContent = `la tasa del turno alcanzó ${ev.umbral_disparado}% (umbral ${umbralMerma}%).`;
        $("panel-merma").classList.remove("d-none");
        if (cfg.esSupervisor) setTimeout(() => window.location.reload(), 4000);
        break;
      case "medida_correctiva":
        $("panel-merma").classList.add("d-none");
        break;
      case "turno":
        actualizarTurno(ev);
        actualizarStats(ev.stats);
        if (cfg.esSupervisor) setTimeout(() => window.location.reload(), 800);
        break;
      case "configuracion":
        $("umbral-confianza").textContent = ev.umbral_confianza;
        $("umbral-merma").textContent = ev.umbral_merma;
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
    badge.className = "badge fs-6 " + clase;
  }

  function iniciarPolling() {
    if (pollingTimer) return;
    estadoCanal("Respaldo HTTP (polling 1 s)", "text-bg-warning");
    pollingTimer = setInterval(() => {
      fetch(`${cfg.estadoUrl}?desde_alerta=${ultimaAlertaId}`, { credentials: "same-origin" })
        .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
        .then(procesarEvento)
        .catch(() => estadoCanal("Sin conexión con el servidor", "text-bg-danger"));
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
      estadoCanal("Tiempo real (WebSocket)", "text-bg-success");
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

  conectar();
})();
