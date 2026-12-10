"""Vistas web del Dashboard (Django Templates + Bootstrap)."""

import logging
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import reportes, services
from .forms import (
    AperturaTurnoForm,
    CamaraForm,
    CierreTurnoForm,
    FiltroReporteForm,
    MedidaCorrectivaForm,
    UmbralesForm,
    UsuarioForm,
)
from .models import (
    AccionAuditoria,
    Alerta,
    AuditoriaCambio,
    EntidadAuditada,
    LoteTurno,
    ParametroOperacion,
    SeguimientoDefecto,
    TipoAlerta,
    Usuario,
)
from .permisos import administrador_requerido, supervisor_requerido

auditoria = logging.getLogger("bfish.auditoria")


@login_required
def dashboard(request):
    turno = services.obtener_turno_activo()
    pendientes = []
    if turno and request.user.es_supervisor:
        pendientes = turno.alertas.filter(
            tipo_alerta=TipoAlerta.MERMA, medida_correctiva__isnull=True
        ).order_by("-timestamp_alerta")
    stats = services.estadisticas_turno(turno) if turno else None
    return render(
        request,
        "calidad/dashboard.html",
        {
            "turno": turno,
            "stats": stats,
            "panel": services.panel_turno(turno, stats),
            "defectos": services.defectos_por_tipo(stats["por_clase"]) if stats else [],
            "plantilla_tarjeta": [services.tarjeta_plantilla()],
            "config": services.config_vigente(),
            "parametros": ParametroOperacion.actual(),
            "form_apertura": AperturaTurnoForm(),
            "form_cierre": CierreTurnoForm(),
            "form_medida": MedidaCorrectivaForm(),
            "form_camara": CamaraForm(),
            "mermas_pendientes": pendientes,
            "evidencias": services.defectuosos_turno(turno, limite=8),
            "transito_ms": settings.BFISH["TRANSITO_MS"],
            # La pantalla de monitoreo permanece abierta durante el turno; las demás
            # páginas expiran por inactividad (SESION_INACTIVIDAD_SEGUNDOS).
            "monitoreo_continuo": True,
        },
    )


@supervisor_requerido
@require_POST
def abrir_turno(request):
    form = AperturaTurnoForm(request.POST)
    if not form.is_valid():
        messages.error(
            request,
            "Seleccione el turno (A o B), escriba el código del lote y confirme la verificación óptica.",
        )
        return redirect("dashboard")
    try:
        turno = services.abrir_turno(
            request.user, form.cleaned_data["nombre_turno"], form.cleaned_data["codigo_lote"]
        )
    except services.ErrorNegocio as exc:
        messages.error(request, str(exc))
    else:
        messages.success(
            request, f"{turno.nombre_turno} abierto con el lote {turno.codigo_lote}. Línea habilitada."
        )
    return redirect("dashboard")


@login_required
@require_POST
def cambiar_camara(request):
    form = CamaraForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Seleccione la cámara que quiere usar.")
        return redirect("dashboard")
    try:
        config = services.cambiar_camara(
            request.user, form.cleaned_data["fuente_camara"], form.cleaned_data["telefono_direccion"]
        )
    except services.ErrorNegocio as exc:
        messages.error(request, str(exc))
    else:
        messages.success(
            request,
            f"Cámara cambiada a «{config.get_fuente_camara_display()}». "
            "El video se actualiza en unos segundos.",
        )
    return redirect("dashboard")


@supervisor_requerido
@require_POST
def cerrar_turno(request, id_turno):
    turno = get_object_or_404(LoteTurno, pk=id_turno)
    form = CierreTurnoForm(request.POST)
    if not form.is_valid():
        messages.error(request, "La merma de balanza debe ser un número de kilogramos mayor o igual a 0.")
        return redirect("dashboard")
    try:
        services.cerrar_turno(turno, request.user, form.cleaned_data.get("merma_balanza_kg"))
    except services.ErrorNegocio as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"Turno #{turno.id_turno} cerrado y métricas consolidadas.")
    return redirect("dashboard")


@supervisor_requerido
@require_POST
def registrar_merma_balanza(request, id_turno):
    turno = get_object_or_404(LoteTurno, pk=id_turno)
    form = CierreTurnoForm(request.POST)
    if not form.is_valid() or form.cleaned_data.get("merma_balanza_kg") is None:
        messages.error(request, "Escriba la merma pesada en kilogramos (número mayor o igual a 0).")
    else:
        services.registrar_merma_balanza(turno, request.user, form.cleaned_data["merma_balanza_kg"])
        messages.success(request, "Merma de balanza registrada en la bitácora de auditoría.")
    return redirect("detalle_turno", id_turno=turno.id_turno)


@supervisor_requerido
@require_POST
def registrar_medida(request, id_alerta):
    alerta = get_object_or_404(Alerta, pk=id_alerta)
    form = MedidaCorrectivaForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Complete la causa, la acción aplicada y el resultado de la medida.")
        return redirect("dashboard")
    try:
        services.registrar_medida_correctiva(
            request.user,
            alerta,
            form.cleaned_data["causa"],
            form.cleaned_data["accion_aplicada"],
            form.cleaned_data["resultado"],
        )
    except services.ErrorNegocio as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Medida correctiva registrada en la bitácora de auditoría.")
    return redirect("dashboard")


@supervisor_requerido
def umbrales(request):
    config = services.config_vigente()
    parametros = ParametroOperacion.actual()
    inicial = {
        "umbral_confianza": config.umbral_confianza,
        "umbral_merma_pct": config.umbral_merma_pct,
        "min_filetes_merma": parametros.min_filetes_merma,
    }
    form = UmbralesForm(request.POST or None, initial=inicial)
    if request.method == "POST" and form.is_valid():
        services.ajustar_umbrales(
            request.user,
            form.cleaned_data["umbral_confianza"],
            form.cleaned_data["umbral_merma_pct"],
            form.cleaned_data["min_filetes_merma"],
        )
        messages.success(request, "Umbrales actualizados. El motor de visión los aplicará de inmediato.")
        return redirect("umbrales")
    historial = (
        AuditoriaCambio.objects.filter(entidad_afectada=EntidadAuditada.CONFIGURACION_UMBRAL)
        .select_related("id_usuario")
        .order_by("-fecha_hora", "-id_auditoria")[:20]
    )
    return render(
        request,
        "calidad/umbrales.html",
        {"form": form, "config": config, "parametros": parametros, "historial": historial},
    )


@supervisor_requerido
def reportes_view(request):
    form = FiltroReporteForm(request.GET or None)
    desde = hasta = None
    if form.is_valid():
        desde, hasta = form.cleaned_data.get("desde"), form.cleaned_data.get("hasta")
    inicio = time.perf_counter()
    turnos = list(reportes.turnos_en_rango(desde, hasta))
    formato = request.GET.get("formato")
    sello = timezone.localtime().strftime("%Y%m%d_%H%M")

    if formato == "csv":
        respuesta = HttpResponse(reportes.generar_csv(turnos), content_type="text/csv; charset=utf-8")
        respuesta["Content-Disposition"] = f'attachment; filename="bfish_reporte_{sello}.csv"'
    elif formato == "pdf":
        pdf = reportes.generar_pdf(turnos, desde, hasta, request.user.username)
        respuesta = HttpResponse(pdf, content_type="application/pdf")
        respuesta["Content-Disposition"] = f'attachment; filename="bfish_reporte_{sello}.pdf"'
    else:
        umbral = float(services.config_vigente().umbral_merma_pct)
        for t in turnos:
            t.tasa = reportes.tasa(t)
            t.fuera = t.tasa > umbral
        respuesta = render(
            request,
            "calidad/reportes.html",
            {
                "form": form,
                "turnos": turnos,
                "resumen": reportes.resumen_periodo(turnos),
                "query": request.GET.urlencode(),
                "umbral_merma": umbral,
                "modelo": services.metricas_modelo(),
                "datos_turnos": [
                    {
                        "id": t.id_turno,
                        "nombre": t.nombre_turno,
                        "fecha": timezone.localtime(t.fecha_inicio).strftime("%d-%m %H:%M"),
                        "tasa": t.tasa,
                        "total": t.n_total,
                    }
                    for t in turnos[:60]
                ],
            },
        )
    duracion = (time.perf_counter() - inicio) * 1000
    respuesta["X-Tiempo-Generacion-ms"] = f"{duracion:.0f}"
    if formato:
        auditoria.info("REPORTE formato=%s usuario=%s ms=%.0f", formato, request.user.id_usuario, duracion)
    return respuesta


@login_required
def evidencia(request, id_filete):
    """Imagen del filete defectuoso. Requiere sesión (no es un archivo público)."""
    seguimiento = get_object_or_404(SeguimientoDefecto, filete_id=id_filete)
    if not seguimiento.evidencia:
        raise Http404("El filete no tiene evidencia.")
    try:
        archivo = seguimiento.evidencia.open("rb")
    except OSError as exc:
        raise Http404("No se encontró el archivo de evidencia.") from exc
    respuesta = FileResponse(archivo, content_type="image/jpeg")
    respuesta["Cache-Control"] = "private, max-age=3600"
    return respuesta


@supervisor_requerido
def detalle_turno(request, id_turno):
    """Trazabilidad de un turno: indicadores, evidencias de defectos y bitácora."""
    turno = get_object_or_404(LoteTurno.objects.select_related("id_usuario", "id_config"), pk=id_turno)
    defectuosos = (
        turno.filetes.filter(resultado="Defectuoso")
        .select_related("seguimiento", "seguimiento__retirado_por")
        .order_by("-timestamp_captura")[:300]
    )
    bitacora = (
        turno.alertas.filter(tipo_alerta=TipoAlerta.MERMA)
        .select_related("medida_correctiva", "medida_correctiva__id_usuario")
        .order_by("-timestamp_alerta")
    )
    # Cambios auditados durante el turno y los que afectan al propio turno.
    fin = turno.fecha_cierre or timezone.now()
    cambios = (
        AuditoriaCambio.objects.filter(
            Q(fecha_hora__gte=turno.fecha_inicio, fecha_hora__lte=fin)
            & ~Q(entidad_afectada=EntidadAuditada.LOTE_TURNO)
            | Q(entidad_afectada=EntidadAuditada.LOTE_TURNO, id_registro=str(turno.id_turno))
        )
        .select_related("id_usuario")
        .order_by("fecha_hora", "id_auditoria")
    )
    stats = services.estadisticas_turno(turno)
    return render(
        request,
        "calidad/turno_detalle.html",
        {
            "turno": turno,
            "stats": stats,
            "panel": services.panel_turno(turno, stats),
            "defectos": services.defectos_por_tipo(stats["por_clase"]),
            "serie": services.serie_merma(turno),
            "defectuosos": defectuosos,
            "bitacora": bitacora,
            "cambios": cambios,
            "form_balanza": CierreTurnoForm(initial={"merma_balanza_kg": turno.merma_balanza_kg}),
        },
    )


@supervisor_requerido
def detalle_turno_csv(request, id_turno):
    turno = get_object_or_404(LoteTurno, pk=id_turno)
    respuesta = HttpResponse(reportes.generar_csv_detalle(turno), content_type="text/csv; charset=utf-8")
    respuesta["Content-Disposition"] = f'attachment; filename="bfish_turno_{turno.id_turno}_filetes.csv"'
    return respuesta


@administrador_requerido
def usuarios(request):
    return render(request, "calidad/usuarios.html", {"usuarios": Usuario.objects.all()})


def _valores_usuario(usuario: Usuario) -> dict:
    return {
        "username": usuario.username,
        "nombre_completo": usuario.nombre_completo,
        "id_rol": usuario.id_rol_id,
        "nombre_rol": usuario.id_rol.nombre_rol,
        "activo": usuario.activo,
    }


@administrador_requerido
def usuario_form(request, id_usuario=None):
    instancia = get_object_or_404(Usuario, pk=id_usuario) if id_usuario else None
    anterior = _valores_usuario(instancia) if instancia else None
    form = UsuarioForm(request.POST or None, instance=instancia)
    if request.method == "POST" and form.is_valid():
        if (
            instancia
            and instancia.pk == request.user.pk
            and (not form.cleaned_data["activo"] or form.cleaned_data["id_rol"] != request.user.id_rol)
        ):
            raise PermissionDenied("No puede desactivar ni degradar su propia cuenta.")
        usuario = form.save()
        if anterior is None:
            accion = AccionAuditoria.CREAR
        elif anterior["activo"] and not usuario.activo:
            accion = AccionAuditoria.DESACTIVAR
        else:
            accion = AccionAuditoria.MODIFICAR
        nuevo = _valores_usuario(usuario)
        if form.cleaned_data.get("password1"):
            nuevo["contrasena"] = "cambiada"  # nunca se guarda el valor ni el hash
        if nuevo != anterior:
            services.registrar_auditoria(
                request.user, EntidadAuditada.USUARIO, usuario.id_usuario, accion, nuevo, anterior
            )
        messages.success(request, f"Usuario «{usuario.username}» guardado.")
        return redirect("usuarios")
    return render(request, "calidad/usuario_form.html", {"form": form, "instancia": instancia})
