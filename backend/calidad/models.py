"""Modelo de datos relacional del sistema (Sección 10.4, Figura 7 y Anexo 8).

Las ocho entidades replican los 56 atributos del diccionario de datos
(Tabla A7), con los mismos nombres de tabla y de columna:

* Control de acceso: Rol y Usuario.
* Operación de la línea: Configuracion_Umbral, Lote_Turno, Registro_Filete y Alerta.
* Trazabilidad de la gestión: Medida_Correctiva y Auditoria_Cambio.

Se agregan tres tablas auxiliares propias del prototipo, que no forman parte
del modelo del informe y no alteran sus atributos: SeguimientoDefecto
(evidencia, latencia y retiro de cada pieza defectuosa), DisponibilidadTurno
(KPI 3) y ParametroOperacion (cámara activa y mínimo de filetes para evaluar
la merma).
"""

import uuid
from decimal import Decimal

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone

# ---------------------------------------------------------------------------
# Control de acceso: Rol y Usuario
# ---------------------------------------------------------------------------


class NombreRol(models.TextChoices):
    """Dominio de nombre_rol (Tabla 4). Herencia: Operario < Supervisor < Administrador."""

    OPERARIO = "Operario", "Operario"
    SUPERVISOR = "Supervisor de Calidad", "Supervisor de Calidad"
    ADMINISTRADOR = "Administrador", "Administrador"


NIVEL_ROL = {NombreRol.OPERARIO: 1, NombreRol.SUPERVISOR: 2, NombreRol.ADMINISTRADOR: 3}

DESCRIPCION_ROL = {
    NombreRol.OPERARIO: "Monitorea la línea, recibe alertas y confirma el retiro de piezas defectuosas.",
    NombreRol.SUPERVISOR: (
        "Abre y cierra turnos, ajusta umbrales, registra medidas correctivas y genera reportes."
    ),
    NombreRol.ADMINISTRADOR: "Todos los permisos del Supervisor, más la gestión de usuarios y roles.",
}


class RolManager(models.Manager):
    def de_nombre(self, nombre: str) -> "Rol":
        """Rol por su nombre; lo crea si falta (los tres se cargan en la migración)."""
        rol, _ = self.get_or_create(
            nombre_rol=nombre, defaults={"descripcion": DESCRIPCION_ROL.get(nombre, "")}
        )
        return rol


class Rol(models.Model):
    """Entidad Rol: perfiles del control de acceso (Tabla 4)."""

    id_rol = models.SmallAutoField(primary_key=True)
    nombre_rol = models.CharField(max_length=30, unique=True, choices=NombreRol.choices)
    descripcion = models.CharField(max_length=150, null=True, blank=True)

    objects = RolManager()

    class Meta:
        db_table = "rol"
        verbose_name = "rol"
        verbose_name_plural = "roles"
        ordering = ["id_rol"]

    def __str__(self) -> str:
        return self.nombre_rol

    @property
    def nivel(self) -> int:
        return NIVEL_ROL.get(self.nombre_rol, 0)


validar_username = RegexValidator(
    r"^[a-z0-9._-]+$",
    "Use solo minúsculas, números, punto, guion o guion bajo, sin espacios.",
)


class UsuarioManager(BaseUserManager):
    """Gestor de cuentas de Usuario. Carga el rol en la misma consulta."""

    use_in_migrations = True

    def get_queryset(self):
        return super().get_queryset().select_related("id_rol")

    def create_user(self, username, password=None, rol=NombreRol.OPERARIO, **extra):
        if not username:
            raise ValueError("El nombre de usuario es obligatorio.")
        if not isinstance(rol, Rol):
            rol = Rol.objects.de_nombre(rol)
        extra.setdefault("nombre_completo", username)
        usuario = self.model(username=username.lower(), id_rol=rol, **extra)
        usuario.set_password(password)
        usuario.save(using=self._db)
        return usuario

    def create_superuser(self, username, password=None, **extra):
        extra.pop("rol", None)
        extra.pop("id_rol", None)
        return self.create_user(username, password, rol=NombreRol.ADMINISTRADOR, **extra)


class Usuario(AbstractBaseUser):
    """Entidad Usuario: cuentas de acceso al sistema."""

    id_usuario = models.AutoField(primary_key=True)
    id_rol = models.ForeignKey(Rol, on_delete=models.PROTECT, db_column="id_rol", related_name="usuarios")
    username = models.CharField(max_length=30, unique=True, validators=[validar_username])
    nombre_completo = models.CharField(max_length=80)
    # Django guarda el hash PBKDF2 con sal en este campo (A.8.5).
    password = models.CharField(max_length=128, db_column="password_hash")
    activo = models.BooleanField(default=True)
    fecha_creacion = models.DateTimeField(default=timezone.now)

    # El diccionario de datos no contempla last_login: se elimina del modelo.
    last_login = None

    objects = UsuarioManager()

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS: list[str] = []

    class Meta:
        db_table = "usuario"
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"
        ordering = ["username"]

    def __str__(self) -> str:
        return f"{self.username} ({self.nombre_rol})"

    @property
    def nombre_rol(self) -> str:
        return self.id_rol.nombre_rol

    @property
    def rol_css(self) -> str:
        """Clase CSS del perfil (OPERARIO, SUPERVISOR o ADMINISTRADOR)."""
        return NombreRol(self.nombre_rol).name

    # --- Compatibilidad con el sistema de autenticación de Django ---
    @property
    def is_active(self) -> bool:
        return self.activo

    @property
    def is_staff(self) -> bool:
        return self.activo and self.nombre_rol == NombreRol.ADMINISTRADOR

    @property
    def is_superuser(self) -> bool:
        return self.is_staff

    def has_perm(self, perm, obj=None) -> bool:
        return self.is_staff

    def has_module_perms(self, app_label) -> bool:
        return self.is_staff

    # --- Control de acceso basado en roles (RBAC) ---
    def tiene_rol_minimo(self, rol: str) -> bool:
        """True si el rol del usuario es igual o superior (herencia de roles)."""
        return self.activo and self.id_rol.nivel >= NIVEL_ROL[rol]

    @property
    def es_supervisor(self) -> bool:
        return self.tiene_rol_minimo(NombreRol.SUPERVISOR)

    @property
    def es_administrador(self) -> bool:
        return self.tiene_rol_minimo(NombreRol.ADMINISTRADOR)


# ---------------------------------------------------------------------------
# Operación de la línea
# ---------------------------------------------------------------------------

UMBRAL_CONFIANZA_DEFECTO = Decimal("0.500")
UMBRAL_MERMA_DEFECTO = Decimal("2.00")


class ConfiguracionUmbralQuerySet(models.QuerySet):
    def vigente_actual(self) -> "ConfiguracionUmbral":
        """Configuración vigente. Sin ninguna creada, los valores de diseño (sin guardar)."""
        config = self.filter(vigente=True).select_related("id_usuario").first()
        if config is None:
            config = ConfiguracionUmbral(
                umbral_confianza=UMBRAL_CONFIANZA_DEFECTO, umbral_merma_pct=UMBRAL_MERMA_DEFECTO
            )
        return config


class ConfiguracionUmbral(models.Model):
    """Entidad Configuracion_Umbral: umbrales de detección y de merma.

    Cada ajuste crea una nueva fila vigente y deja la anterior como histórica,
    de modo que cada turno conserva los umbrales con que se abrió (id_config).
    """

    id_config = models.AutoField(primary_key=True)
    id_usuario = models.ForeignKey(
        Usuario, on_delete=models.PROTECT, db_column="id_usuario", related_name="configuraciones"
    )
    umbral_confianza = models.DecimalField(
        max_digits=4,
        decimal_places=3,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("1"))],
        help_text="Puntaje mínimo de confianza para aceptar una detección (0 a 1).",
    )
    umbral_merma_pct = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        default=UMBRAL_MERMA_DEFECTO,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("99.99"))],
        help_text="Umbral de la alerta acumulativa de merma, en porcentaje.",
    )
    vigente_desde = models.DateTimeField(default=timezone.now)
    vigente = models.BooleanField(default=True)

    objects = ConfiguracionUmbralQuerySet.as_manager()

    class Meta:
        db_table = "configuracion_umbral"
        verbose_name = "configuración de umbrales"
        verbose_name_plural = "configuraciones de umbrales"
        ordering = ["-vigente_desde"]
        constraints = [
            # Índice único parcial: a lo más una configuración vigente.
            models.UniqueConstraint(
                fields=["vigente"], condition=models.Q(vigente=True), name="una_config_vigente"
            ),
            models.CheckConstraint(
                condition=models.Q(umbral_confianza__gte=0, umbral_confianza__lte=1),
                name="umbral_confianza_rango",
            ),
            models.CheckConstraint(
                condition=models.Q(umbral_merma_pct__gte=0, umbral_merma_pct__lte=Decimal("99.99")),
                name="umbral_merma_rango",
            ),
        ]

    def __str__(self) -> str:
        return f"#{self.id_config} confianza {self.umbral_confianza} / merma {self.umbral_merma_pct} %"


class NombreTurno(models.TextChoices):
    """Turnos de la línea primaria según la programación de la planta."""

    TURNO_A = "Turno A", "Turno A"
    TURNO_B = "Turno B", "Turno B"


class EstadoTurno(models.TextChoices):
    ABIERTO = "Abierto", "Abierto"
    CERRADO = "Cerrado", "Cerrado"


class LoteTurnoQuerySet(models.QuerySet):
    def activos(self):
        return self.filter(estado=EstadoTurno.ABIERTO)


validar_codigo_lote = RegexValidator(
    r"^[A-Za-z0-9._/-]+$", "Use letras, números, punto, guion o barra, sin espacios."
)


class LoteTurno(models.Model):
    """Entidad Lote_Turno: jornada de inspección y lote de producción."""

    id_turno = models.BigAutoField(primary_key=True)
    id_usuario = models.ForeignKey(
        Usuario, on_delete=models.PROTECT, db_column="id_usuario", related_name="turnos"
    )
    id_config = models.ForeignKey(
        ConfiguracionUmbral, on_delete=models.PROTECT, db_column="id_config", related_name="turnos"
    )
    codigo_lote = models.CharField(max_length=20, validators=[validar_codigo_lote])
    nombre_turno = models.CharField(max_length=20, choices=NombreTurno.choices)
    fecha_inicio = models.DateTimeField(default=timezone.now)
    fecha_cierre = models.DateTimeField(null=True, blank=True)
    estado = models.CharField(max_length=10, choices=EstadoTurno.choices, default=EstadoTurno.ABIERTO)
    merma_balanza_kg = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Merma pesada en la balanza de planta al cierre (KPI 4).",
    )

    objects = LoteTurnoQuerySet.as_manager()

    class Meta:
        db_table = "lote_turno"
        verbose_name = "lote / turno"
        verbose_name_plural = "lotes / turnos"
        ordering = ["-fecha_inicio"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(fecha_cierre__isnull=True)
                | models.Q(fecha_cierre__gt=models.F("fecha_inicio")),
                name="cierre_posterior_inicio",
            ),
            models.CheckConstraint(
                condition=models.Q(estado=EstadoTurno.ABIERTO, fecha_cierre__isnull=True)
                | models.Q(estado=EstadoTurno.CERRADO, fecha_cierre__isnull=False),
                name="estado_turno_coherente",
            ),
            models.CheckConstraint(
                condition=models.Q(merma_balanza_kg__isnull=True) | models.Q(merma_balanza_kg__gte=0),
                name="merma_balanza_no_negativa",
            ),
            # Un solo turno abierto a la vez en la línea primaria.
            models.UniqueConstraint(
                fields=["estado"],
                condition=models.Q(estado=EstadoTurno.ABIERTO),
                name="un_turno_abierto",
            ),
        ]

    def __str__(self) -> str:
        return f"#{self.id_turno} {self.nombre_turno} ({self.codigo_lote})"

    @property
    def activo(self) -> bool:
        return self.estado == EstadoTurno.ABIERTO

    @property
    def total_filetes(self) -> int:
        """Atributo derivado (/total_filetes): COUNT sobre Registro_Filete; no se almacena."""
        return self.filetes.count()


class ResultadoFilete(models.TextChoices):
    CONFORME = "Conforme", "Conforme"
    DEFECTUOSO = "Defectuoso", "Defectuoso"


class ClaseDefecto(models.TextChoices):
    """Cuatro categorías de defectos definidas con la contraparte (KPI 1)."""

    HEMATOMA = "Hematoma", "Hematoma"
    ESPINA = "Espina o agalla", "Espina o agalla"
    CORTE = "Anomalía de corte", "Anomalía de corte"
    DESCOLORACION = "Descoloración", "Descoloración"


class RegistroFilete(models.Model):
    """Entidad Registro_Filete: resultado de la inspección de cada pieza."""

    id_filete = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    id_turno = models.ForeignKey(
        LoteTurno, on_delete=models.PROTECT, db_column="id_turno", related_name="filetes"
    )
    id_track = models.IntegerField(
        validators=[MinValueValidator(0)],
        help_text="Identificador asignado por ByteTrack; único dentro del turno.",
    )
    timestamp_captura = models.DateTimeField()
    resultado = models.CharField(max_length=12, choices=ResultadoFilete.choices)
    clase_defecto = models.CharField(max_length=30, choices=ClaseDefecto.choices, null=True, blank=True)
    confianza_yolo = models.DecimalField(
        max_digits=4,
        decimal_places=3,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("1"))],
    )

    class Meta:
        db_table = "registro_filete"
        verbose_name = "registro de filete"
        verbose_name_plural = "registros de filetes"
        ordering = ["-timestamp_captura"]
        indexes = [models.Index(fields=["id_turno", "resultado"], name="filete_turno_resultado_idx")]
        constraints = [
            # Evita contar dos veces la misma pieza dentro del turno (RF5).
            models.UniqueConstraint(fields=["id_turno", "id_track"], name="track_unico_por_turno"),
            models.CheckConstraint(
                condition=models.Q(confianza_yolo__gte=0, confianza_yolo__lte=1),
                name="confianza_rango_valido",
            ),
            # clase_defecto es nula si y solo si el filete es conforme.
            models.CheckConstraint(
                condition=(
                    models.Q(resultado=ResultadoFilete.CONFORME, clase_defecto__isnull=True)
                    | models.Q(resultado=ResultadoFilete.DEFECTUOSO, clase_defecto__isnull=False)
                ),
                name="clase_defecto_coherente",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.id_filete} {self.resultado}"


class TipoAlerta(models.TextChoices):
    DEFECTO = "Defecto", "Defecto"
    MERMA = "Merma", "Merma"


class EstadoAlerta(models.TextChoices):
    ACTIVA = "Activa", "Activa"
    ATENDIDA = "Atendida", "Atendida"
    CERRADA = "Cerrada", "Cerrada"


class Alerta(models.Model):
    """Entidad Alerta: alertas de defecto (RF4 a) y de merma (RF4 b)."""

    id_alerta = models.BigAutoField(primary_key=True)
    id_turno = models.ForeignKey(
        LoteTurno, on_delete=models.PROTECT, db_column="id_turno", related_name="alertas"
    )
    id_filete = models.ForeignKey(
        RegistroFilete,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="id_filete",
        related_name="alertas",
    )
    tipo_alerta = models.CharField(max_length=10, choices=TipoAlerta.choices)
    valor_detectado = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        help_text="Tasa de descarte del turno (%) en Merma o confianza de la detección (%) en Defecto.",
    )
    umbral_disparado = models.DecimalField(
        max_digits=5, decimal_places=2, help_text="Umbral vigente superado, en porcentaje."
    )
    estado = models.CharField(max_length=10, choices=EstadoAlerta.choices, default=EstadoAlerta.ACTIVA)
    timestamp_alerta = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "alerta"
        verbose_name = "alerta"
        verbose_name_plural = "alertas"
        ordering = ["-timestamp_alerta"]
        indexes = [models.Index(fields=["id_turno", "tipo_alerta"], name="alerta_turno_tipo_idx")]
        constraints = [
            # La alerta de defecto apunta a la pieza; la de merma, al turno completo.
            models.CheckConstraint(
                condition=models.Q(tipo_alerta=TipoAlerta.DEFECTO, id_filete__isnull=False)
                | models.Q(tipo_alerta=TipoAlerta.MERMA, id_filete__isnull=True),
                name="filete_segun_tipo_alerta",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.tipo_alerta} {self.valor_detectado} % ({self.estado})"


# ---------------------------------------------------------------------------
# Trazabilidad de la gestión
# ---------------------------------------------------------------------------


class ResultadoMedida(models.TextChoices):
    NORMALIZADA = "Normalizada", "Normalizada"
    LINEA_DETENIDA = "Línea detenida", "Línea detenida"


class MedidaCorrectiva(models.Model):
    """Entidad Medida_Correctiva: atención de las alertas de merma (CU-08)."""

    id_medida = models.BigAutoField(primary_key=True)
    id_alerta = models.OneToOneField(
        Alerta, on_delete=models.PROTECT, db_column="id_alerta", related_name="medida_correctiva"
    )
    id_usuario = models.ForeignKey(
        Usuario, on_delete=models.PROTECT, db_column="id_usuario", related_name="medidas"
    )
    causa = models.CharField(max_length=200)
    accion_aplicada = models.CharField(max_length=250)
    resultado = models.CharField(max_length=20, choices=ResultadoMedida.choices)
    fecha_registro = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "medida_correctiva"
        verbose_name = "medida correctiva"
        verbose_name_plural = "medidas correctivas"
        ordering = ["-fecha_registro"]

    def __str__(self) -> str:
        return f"{self.resultado}: {self.accion_aplicada[:40]}"


class EntidadAuditada(models.TextChoices):
    CONFIGURACION_UMBRAL = "Configuracion_Umbral", "Configuracion_Umbral"
    MEDIDA_CORRECTIVA = "Medida_Correctiva", "Medida_Correctiva"
    LOTE_TURNO = "Lote_Turno", "Lote_Turno"
    USUARIO = "Usuario", "Usuario"
    ROL = "Rol", "Rol"


class AccionAuditoria(models.TextChoices):
    CREAR = "Crear", "Crear"
    MODIFICAR = "Modificar", "Modificar"
    DESACTIVAR = "Desactivar", "Desactivar"


class AuditoriaCambio(models.Model):
    """Entidad Auditoria_Cambio: registro de cambios (ISO/IEC 27001:2022, A.8.15).

    Solo admite inserciones: el modelo rechaza modificar o borrar filas y la
    migración agrega disparadores que lo impiden también por SQL.
    """

    id_auditoria = models.BigAutoField(primary_key=True)
    id_usuario = models.ForeignKey(
        Usuario, on_delete=models.PROTECT, db_column="id_usuario", related_name="auditorias"
    )
    entidad_afectada = models.CharField(max_length=40, choices=EntidadAuditada.choices)
    id_registro = models.CharField(max_length=40)
    accion = models.CharField(max_length=10, choices=AccionAuditoria.choices)
    valor_anterior = models.JSONField(null=True, blank=True)
    valor_nuevo = models.JSONField()
    fecha_hora = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "auditoria_cambio"
        verbose_name = "auditoría de cambio"
        verbose_name_plural = "auditoría de cambios"
        ordering = ["-fecha_hora", "-id_auditoria"]
        indexes = [models.Index(fields=["entidad_afectada", "fecha_hora"], name="auditoria_entidad_idx")]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(accion=AccionAuditoria.CREAR) | models.Q(valor_anterior__isnull=True),
                name="crear_sin_valor_anterior",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.accion} {self.entidad_afectada} #{self.id_registro}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Auditoria_Cambio solo admite inserciones.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Auditoria_Cambio solo admite inserciones.")


# ---------------------------------------------------------------------------
# Tablas auxiliares del prototipo (no forman parte de las 8 entidades)
# ---------------------------------------------------------------------------


def ruta_evidencia(instancia: "SeguimientoDefecto", nombre: str) -> str:
    """evidencias/AAAA/MM/DD/<id_filete>.jpg (fecha local de captura)."""
    fecha = timezone.localtime(instancia.filete.timestamp_captura)
    return f"evidencias/{fecha:%Y/%m/%d}/{instancia.filete_id}.jpg"


class SeguimientoDefecto(models.Model):
    """Evidencia, latencia de la alerta y retiro de cada filete defectuoso.

    Complementa a Registro_Filete y Alerta sin modificar su diccionario de
    datos: guarda el fotograma con el defecto marcado (ISO 9001, 7.5), la
    latencia captura a alerta (KPI 2) y la confirmación del retiro manual por
    el operario (prueba de aceptación).
    """

    filete = models.OneToOneField(
        RegistroFilete,
        on_delete=models.PROTECT,
        primary_key=True,
        db_column="id_filete",
        related_name="seguimiento",
    )
    evidencia = models.FileField(
        upload_to=ruta_evidencia,
        blank=True,
        default="",
        help_text="Fotograma del filete con el defecto marcado (JPEG).",
    )
    latencia_ms = models.FloatField(
        null=True, blank=True, help_text="KPI 2: captura en cámara hasta alerta en pantalla (ms)."
    )
    retirado_en = models.DateTimeField(null=True, blank=True)
    retirado_por = models.ForeignKey(
        Usuario,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="retirado_por",
        related_name="retiros",
    )
    tiempo_reaccion_ms = models.FloatField(
        null=True, blank=True, help_text="Desde la alerta visual hasta la confirmación del retiro (ms)."
    )

    class Meta:
        db_table = "seguimiento_defecto"
        verbose_name = "seguimiento de defecto"
        verbose_name_plural = "seguimiento de defectos"

    def __str__(self) -> str:
        return f"{self.filete_id} {'retirado' if self.retirado_en else 'pendiente'}"


class FuenteCamara(models.TextChoices):
    TELEFONO = "telefono", "Cámara del teléfono"
    WEBCAM = "webcam", "Webcam del computador"


class ParametroOperacion(models.Model):
    """Parámetros de operación del prototipo (registro único).

    No son umbrales de calidad (esos están en Configuracion_Umbral): indican
    qué cámara usa el motor de visión y desde cuántos filetes se evalúa la
    tasa de merma, para no alertar con muestras muy pequeñas.
    """

    min_filetes_merma = models.PositiveIntegerField(
        default=20,
        help_text="Filetes mínimos procesados antes de evaluar la tasa de merma.",
    )
    fuente_camara = models.CharField(
        max_length=10,
        choices=FuenteCamara.choices,
        default=FuenteCamara.TELEFONO,
        help_text="Cámara que usa el motor de visión.",
    )
    telefono_direccion = models.CharField(
        max_length=200,
        blank=True,
        default="",
        help_text="Dirección del video de DroidCam en el teléfono, p. ej. http://192.168.0.10:4747/video",
    )
    actualizado_por = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, null=True, blank=True, db_column="actualizado_por"
    )
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "parametro_operacion"
        verbose_name = "parámetros de operación"
        verbose_name_plural = "parámetros de operación"

    def __str__(self) -> str:
        return f"Cámara {self.fuente_camara}, merma desde {self.min_filetes_merma} filetes"

    def save(self, *args, **kwargs):
        self.pk = 1  # registro único
        super().save(*args, **kwargs)

    @classmethod
    def actual(cls) -> "ParametroOperacion":
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class DisponibilidadTurno(models.Model):
    """KPI 3: tiempo con la estación de captura operativa dentro de cada turno.

    Se acumula con los latidos del motor de visión (cada 2 s): solo cuenta el
    tiempo en que la cámara estuvo conectada y el motor respondiendo.
    """

    turno = models.OneToOneField(
        LoteTurno,
        on_delete=models.CASCADE,
        primary_key=True,
        db_column="id_turno",
        related_name="disponibilidad",
    )
    segundos_operativos = models.FloatField(default=0.0)
    desconexiones_camara = models.PositiveIntegerField(default=0)
    ultimo_latido = models.DateTimeField(null=True, blank=True)
    ultimo_estado = models.CharField(max_length=20, blank=True, default="")

    class Meta:
        db_table = "disponibilidad_turno"
        verbose_name = "disponibilidad del turno"
        verbose_name_plural = "disponibilidad de turnos"

    def __str__(self) -> str:
        return f"Turno {self.turno_id}: {self.segundos_operativos:.0f} s operativos"
