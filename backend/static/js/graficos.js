/* Gráficos SVG livianos para trazabilidad y reportes (sin librerías externas).
 *
 * Criterios: un solo color para la magnitud (--dato), la meta como una línea
 * sólida rotulada, grilla en línea fina y un tooltip al pasar el cursor.
 */
(function () {
  "use strict";

  const NS = "http://www.w3.org/2000/svg";
  const fmt = (v, d = 1) => v.toLocaleString("es-CL", { minimumFractionDigits: d, maximumFractionDigits: d });

  function el(nombre, attrs = {}, padre) {
    const nodo = document.createElementNS(NS, nombre);
    Object.entries(attrs).forEach(([k, v]) => nodo.setAttribute(k, v));
    if (padre) padre.append(nodo);
    return nodo;
  }

  function escala(dMin, dMax, rMin, rMax) {
    const span = dMax - dMin || 1;
    return (v) => rMin + ((v - dMin) / span) * (rMax - rMin);
  }

  function marcasY(maximo) {
    const paso = maximo <= 4 ? 1 : maximo <= 10 ? 2 : maximo <= 25 ? 5 : maximo <= 50 ? 10 : 20;
    const marcas = [];
    for (let v = 0; v <= maximo + 1e-9; v += paso) marcas.push(v);
    return marcas;
  }

  function tooltip(contenedor) {
    const t = document.createElement("div");
    t.className = "tooltip-grafico";
    t.hidden = true;
    contenedor.append(t);
    return t;
  }

  // ------------------------------------------------ evolución de la merma
  window.graficoMerma = function (contenedor, serie, umbral) {
    if (!serie.length) {
      contenedor.insertAdjacentHTML("beforeend", '<p class="vacio mb-0">Aún no hay filetes inspeccionados en este turno.</p>');
      return;
    }
    const W = 720, H = 260, m = { t: 16, r: 74, b: 34, l: 40 };
    const maxY = Math.max(umbral * 2, ...serie.map((p) => p.tasa)) * 1.08;
    const ticks = marcasY(maxY);
    const yMax = ticks[ticks.length - 1];
    const x = escala(serie[0].n, serie[serie.length - 1].n, m.l, W - m.r);
    const y = escala(0, yMax, H - m.b, m.t);
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, class: "grafico-svg", role: "img",
      "aria-label": `Merma acumulada del turno: termina en ${fmt(serie[serie.length - 1].tasa)} %, meta ${fmt(umbral)} %` });

    el("rect", { x: m.l, y: m.t, width: W - m.l - m.r, height: Math.max(0, y(umbral) - m.t), class: "zona-alerta" }, svg);
    ticks.forEach((v) => {
      el("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), class: "grilla" }, svg);
      el("text", { x: m.l - 8, y: y(v) + 4, "text-anchor": "end", class: "eje-texto" }, svg).textContent = `${v} %`;
    });
    [serie[0], serie[Math.floor(serie.length / 2)], serie[serie.length - 1]].forEach((p, i) => {
      el("text", { x: x(p.n), y: H - 10, "text-anchor": ["start", "middle", "end"][i], class: "eje-texto" }, svg)
        .textContent = `filete ${p.n} · ${p.hora}`;
    });
    el("line", { x1: m.l, x2: W - m.r, y1: y(umbral), y2: y(umbral), class: "meta-linea" }, svg);
    el("text", { x: W - m.r + 8, y: y(umbral) + 4, class: "meta-texto" }, svg).textContent = `Meta ${fmt(umbral)} %`;

    const d = serie.map((p, i) => `${i ? "L" : "M"}${x(p.n).toFixed(1)},${y(p.tasa).toFixed(1)}`).join("");
    el("path", { d: `${d}L${x(serie[serie.length - 1].n)},${y(0)}L${x(serie[0].n)},${y(0)}Z`, class: "area" }, svg);
    el("path", { d, class: "serie" }, svg);
    const ultimo = serie[serie.length - 1];
    el("circle", { cx: x(ultimo.n), cy: y(ultimo.tasa), r: 4.5, class: "punto-cursor" }, svg);
    el("text", { x: x(ultimo.n) + 8, y: y(ultimo.tasa) - 8, class: "meta-texto" }, svg).textContent = `${fmt(ultimo.tasa)} %`;

    const cursor = el("line", { y1: m.t, y2: H - m.b, class: "cursor", visibility: "hidden" }, svg);
    const punto = el("circle", { r: 5, class: "punto-cursor", visibility: "hidden" }, svg);
    const zona = el("rect", { x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, fill: "transparent" }, svg);
    contenedor.append(svg);
    const tip = tooltip(contenedor);
    const mover = (evt) => {
      const caja = svg.getBoundingClientRect();
      const px = ((evt.clientX - caja.left) / caja.width) * W;
      const p = serie.reduce((a, b) => (Math.abs(x(b.n) - px) < Math.abs(x(a.n) - px) ? b : a));
      cursor.setAttribute("x1", x(p.n)); cursor.setAttribute("x2", x(p.n)); cursor.setAttribute("visibility", "visible");
      punto.setAttribute("cx", x(p.n)); punto.setAttribute("cy", y(p.tasa)); punto.setAttribute("visibility", "visible");
      tip.textContent = `${p.hora} · filete ${p.n} · merma ${fmt(p.tasa)} %`;
      tip.style.left = `${(x(p.n) / W) * caja.width + (caja.left - contenedor.getBoundingClientRect().left)}px`;
      tip.style.top = `${(y(p.tasa) / H) * caja.height + (caja.top - contenedor.getBoundingClientRect().top)}px`;
      tip.hidden = false;
    };
    zona.addEventListener("pointermove", mover);
    zona.addEventListener("pointerleave", () => {
      tip.hidden = true; cursor.setAttribute("visibility", "hidden"); punto.setAttribute("visibility", "hidden");
    });
  };

  // ------------------------------------------------ merma por turno (columnas)
  window.graficoTurnos = function (contenedor, turnos, umbral) {
    if (!turnos.length) {
      contenedor.insertAdjacentHTML("beforeend", '<p class="vacio mb-0">No hay turnos en el periodo.</p>');
      return;
    }
    const datos = turnos.slice().reverse();  // de más antiguo a más reciente
    const W = 720, H = 250, m = { t: 16, r: 74, b: 36, l: 40 };
    const maxY = Math.max(umbral * 2, ...datos.map((t) => t.tasa)) * 1.08;
    const ticks = marcasY(maxY);
    const y = escala(0, ticks[ticks.length - 1], H - m.b, m.t);
    const ancho = (W - m.l - m.r) / datos.length;
    const barra = Math.max(3, Math.min(28, ancho - 4));
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, class: "grafico-svg", role: "img",
      "aria-label": `Merma de ${datos.length} turnos; ${datos.filter((t) => t.tasa > umbral).length} sobre la meta de ${fmt(umbral)} %` });
    ticks.forEach((v) => {
      el("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), class: "grilla" }, svg);
      el("text", { x: m.l - 8, y: y(v) + 4, "text-anchor": "end", class: "eje-texto" }, svg).textContent = `${v} %`;
    });
    const tip = tooltip(contenedor);
    datos.forEach((t, i) => {
      const cx = m.l + ancho * i + ancho / 2;
      const alto = Math.max(1, y(0) - y(t.tasa));
      const fuera = t.tasa > umbral;
      // Extremo superior redondeado de 4 px, anclado a la línea base.
      const x0 = cx - barra / 2, y0 = y(0) - alto, r = Math.min(4, barra / 2, alto);
      el("path", {
        d: `M${x0},${y(0)}V${y0 + r}Q${x0},${y0} ${x0 + r},${y0}H${x0 + barra - r}Q${x0 + barra},${y0} ${x0 + barra},${y0 + r}V${y(0)}Z`,
        class: fuera ? "columna columna--fuera" : "columna",
      }, svg);
      const zona = el("rect", { x: m.l + ancho * i, y: m.t, width: ancho, height: H - m.t - m.b, fill: "transparent" }, svg);
      zona.addEventListener("pointerenter", () => {
        const caja = svg.getBoundingClientRect();
        const base = contenedor.getBoundingClientRect();
        tip.textContent = `${t.nombre} · ${t.fecha} · merma ${fmt(t.tasa)} %${fuera ? " (sobre la meta)" : ""} · ${t.total} filetes`;
        tip.style.left = `${(cx / W) * caja.width + caja.left - base.left}px`;
        tip.style.top = `${(y0 / H) * caja.height + caja.top - base.top}px`;
        tip.hidden = false;
      });
      zona.addEventListener("pointerleave", () => { tip.hidden = true; });
      if (datos.length <= 12 || i === 0 || i === datos.length - 1) {
        el("text", { x: cx, y: H - 12, "text-anchor": "middle", class: "eje-texto" }, svg).textContent = `#${t.id}`;
      }
    });
    el("line", { x1: m.l, x2: W - m.r, y1: y(umbral), y2: y(umbral), class: "meta-linea" }, svg);
    el("text", { x: W - m.r + 8, y: y(umbral) + 4, class: "meta-texto" }, svg).textContent = `Meta ${fmt(umbral)} %`;
    contenedor.append(svg);
  };
})();
