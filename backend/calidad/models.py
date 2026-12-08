"""Modelo de datos relacional del sistema (Anexo 5 - Diccionario de datos).

Las cuatro entidades principales replican exactamente los 24 atributos del
diccionario de datos: Usuario_Roles, Lote_Turno, Registro_Filete y Alerta.
Se agregan dos tablas auxiliares necesarias para la operación del prototipo:
ConfiguracionSistema (umbrales vigentes ajustables por el Supervisor) y
MedidaCorrectiva (registro de la acción aplicada ante una alerta crítica,
Proceso 3 del BPMN).
"""

import uuid

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class Rol(models.TextChoices):
    """Perfiles de privilegio con herencia: Operario < Supervisor < Administrador."""

    OPERARIO = "OPERARIO", "Operario"
    SUPERVISOR = "SUPERVISOR", "Supervisor de Calidad"
    ADMINISTRADOR = "ADMINISTRADOR", "Administrador"


NIVEL_ROL = {Rol.OPERARIO: 1, Rol.SUPERVISOR: 2, Rol.ADMINISTRADOR: 3}


class UsuarioRolesManager(BaseUserManager):
    """Gestor de cuentas de Usuario_Roles."""

    use_in_migrations = True

    def create_user(self, username, password=None, rol=Rol.OPERARIO, **extra):
        if not username:
            raise ValueError("El nombre de usuario es obligatorio.")
        usuario = self.model(username=username, rol=rol, **extra)
        usuario.set_password(password)
        usuario.save(using=self._db)
        return usuario

    def create_superuser(self, username, password=None, **extra):
        extra.pop("rol", None)
        return self.create_user(username, password, rol=Rol.ADMINISTRADOR, **extra)


class UsuarioRoles(AbstractBaseUser):
    """Entidad Usuario_Roles: cuentas, credenciales cifradas y perfil de acceso."""

    id_usuario = models.AutoField(primary_key=True)
    username = models.CharField(max_length=150, unique=True)
    # Django guarda el hash PBKDF2 con sal en este campo (A.8.5).
    password = models.CharField(max_length=128, db_column="password_hash")
    rol = models.CharField(max_length=20, choices=Rol.choices, default=Rol.OPERARIO)
    fecha_creacion = models.DateField(default=timezone.localdate)
    activo = models.BooleanField(default=True)

    # El diccionario de datos no contempla last_login: se elimina del modelo.
    last_login = None

    objects = UsuarioRolesManager()

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS: list[str] = []

    class Meta:
        db_table = "usuario_roles"
        verbose_name = "usuario"
        verbose_name_plural = "usuarios y roles"
        ordering = ["username"]

    def __str__(self) -> str:
        return f"{self.username} ({self.get_rol_display()})"

    # --- Compatibilidad con el sistema de autenticación de Django ---
    @property
    def is_active(self) -> bool:
        return self.activo

    @property
    def is_staff(self) -> bool:
        return self.activo and self.rol == Rol.ADMINISTRADOR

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
        return self.activo and NIVEL_ROL.get(self.rol, 0) >= NIVEL_ROL[rol]

    @property
    def es_supervisor(self) -> bool:
        return self.tiene_rol_minimo(Rol.SUPERVISOR)

    @property
    def es_administrador(self) -> bool:
        return self.tiene_rol_minimo(Rol.ADMINISTRADOR)


class NombreTurno(models.TextChoices):
    """Turnos normalizados de la línea primaria."""

    TURNO_A = "Turno A", "Turno A"
    TURNO_B = "Turno B", "Turno B"


class LoteTurnoQuerySet(models.QuerySet):
    def activos(self):
        return self.filter(fecha_cierre__isnull=True)


class LoteTurno(models.Model):
    """Entidad Lote_Turno: apertura, cierre y volumen procesado por jornada."""

    id_turno = models.BigAutoField(primary_key=True)
    id_usuario = models.ForeignKey(
        UsuarioRoles,
        on_delete=models.PROTECT,
        db_column="id_usuario",
        related_name="turnos",
    )
    fecha_inicio = models.DateTimeField(default=timezone.now)
    fecha_cierre = models.DateTimeField(null=True, blank=True)
    nombre_turno = models.CharField(max_length=60, choices=NombreTurno.choices)
    total_filetes = models.IntegerField(default=0)

    objects = LoteTurnoQuerySet.as_manager()

    class Meta:
        db_table = "lote_turno"
        verbose_name = "lote / turno"
        verbose_name_plural = "lotes / turnos"
        ordering = ["-fecha_inicio"]
        # La regla "un solo turno abierto a la vez" se garantiza en
        # services.abrir_turno() mediante bloqueo transaccional.
        constraints = [
            models.CheckConstraint(
                condition=models.Q(total_filetes__gte=0), name="total_filetes_no_negativo"
            ),
        ]

    def __str__(self) -> str:
        return f"#{self.id_turno} {self.nombre_turno}"

    @property
    def activo(self) -> bool:
        return self.fecha_cierre is None


class ResultadoFilete(models.TextChoices):
    CONFORME = "Conforme", "Conforme"
    DEFECTUOSO = "Defectuoso", "Defectuoso"


class ClaseDefecto(models.TextChoices):
    """Cuatro categorías de defectos definidas con la contraparte (KPI 1)."""

    HEMATOMA = "Hematoma", "Hematoma o mancha de sangre > 5 mm"
    ESPINA = "Espina", "Restos de espinas o agallas"
    CORTE = "Anomalia de corte", "Anomalía de corte o deformación física"
    DESCOLORACION = "Descoloracion", "Descoloración o manchas de piel"


class RegistroFilete(models.Model):
    """Entidad Registro_Filete: resultado y metadatos de cada inferencia YOLOv8."""

    id_filete = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    id_turno = models.ForeignKey(
        LoteTurno,
        on_delete=models.PROTECT,
        db_column="id_turno",
        related_name="filetes",
    )
    timestamp_captura = models.DateTimeField()
    resultado = models.CharField(max_length=20, choices=ResultadoFilete.choices)
    clase_defecto = models.CharField(max_length=30, choices=ClaseDefecto.choices, null=True, blank=True)
    confianza_yolo = models.FloatField(validators=[MinValueValidator(0.0), MaxValueValidator(1.0)])

    class Meta:
        db_table = "registro_filete"
        verbose_name = "registro de filete"
        verbose_name_plural = "registros de filetes"
        ordering = ["-timestamp_captura"]
        indexes = [models.Index(fields=["id_turno", "resultado"], name="filete_turno_resultado_idx")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(confianza_yolo__gte=0.0, confianza_yolo__lte=1.0),
                name="confianza_rango_valido",
            ),
            # clase_defecto es nula si y solo si el filete es conforme.
            models.CheckConstraint(
                condition=(
                    models.Q(resultado="Conforme", clase_defecto__isnull=True)
                    | models.Q(resultado="Defectuoso", clase_defecto__isnull=False)
                ),
                name="clase_defecto_coherente",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.id_filete} {self.resultado}"


class TipoAlerta(models.TextChoices):
    DEFECTO_UNITARIO = "Defecto Unitario", "Defecto Unitario"
    MERMA_CRITICA = "Merma Critica", "Merma Crítica"
    AJUSTE_UMBRAL = "Ajuste de Umbral", "Ajuste de Umbral"
    FALLA_CAMARA = "Falla de Camara", "Falla de Cámara"


class Alerta(models.Model):
    """Entidad Alerta: desviaciones críticas y bitácora de auditoría."""

    id_alerta = models.BigAutoField(primary_key=True)
    id_turno = models.ForeignKey(
        LoteTurno,
        on_delete=models.PROTECT,
        db_column="id_turno",
        related_name="alertas",
    )
    id_usuario = models.ForeignKey(
        UsuarioRoles,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="id_usuario",
        related_name="alertas",
    )
    tipo_alerta = models.CharField(max_length=30, choices=TipoAlerta.choices)
    umbral_disparado = models.FloatField()
    timestamp_alerta = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "alerta"
        verbose_name = "alerta"
        verbose_name_plural = "alertas"
        ordering = ["-timestamp_alerta"]
        indexes = [models.Index(fields=["id_turno", "tipo_alerta"], name="alerta_turno_tipo_idx")]

    def __str__(self) -> str:
        return f"{self.tipo_alerta} ({self.umbral_disparado}) {self.timestamp_alerta:%H:%M:%S}"


# ---------------------------------------------------------------------------
# Tablas auxiliares (no forman parte de las 4 entidades del Anexo 5)
# ---------------------------------------------------------------------------


def ruta_evidencia(instancia: "SeguimientoDefecto", nombre: str) -> str:
    """evidencias/AAAA/MM/DD/<id_filete>.jpg (fecha local de captura)."""
    fecha = timezone.localtime(instancia.filete.timestamp_captura)
    return f"evidencias/{fecha:%Y/%m/%d}/{instancia.filete_id}.jpg"


class SeguimientoDefecto(models.Model):
    """Evidencia, latencia de la alerta y retiro de cada filete defectuoso.

    Complementa a Registro_Filete y Alerta sin modificar su diccionario de
    datos: guarda el fotograma con el defecto marcado (ISO 9001, 7.5), la
    latencia captura→alerta (KPI 2) y la confirmación del retiro manual por
    el operario (prueba de aceptación UAT, Tabla 16).
    """

    filete = models.OneToOneField(
        RegistroFilete,
        on_delete=models.PROTECT,
        primary_key=True,
        db_column="id_filete",
        related_name="seguimiento",
    )
    alerta = models.OneToOneField(
        Alerta,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="id_alerta",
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
        UsuarioRoles,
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


class ConfiguracionSistema(models.Model):
    """Umbrales vigentes del sistema (registro único). Ajustables por Supervisor."""

    umbral_confianza = models.FloatField(
        default=0.50,
        validators=[MinValueValidator(0.05), MaxValueValidator(0.99)],
        help_text="Confianza mínima de YOLOv8 para considerar un defecto (0-1).",
    )
    umbral_merma = models.FloatField(
        default=2.0,
        validators=[MinValueValidator(0.1), MaxValueValidator(50.0)],
        help_text="Porcentaje de merma del turno que dispara la alerta crítica.",
    )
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
        help_text=("Dirección del video de DroidCam en el teléfono, p. ej. http://192.168.0.10:4747/video"),
    )
    actualizado_por = models.ForeignKey(UsuarioRoles, on_delete=models.SET_NULL, null=True, blank=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "configuracion_sistema"
        verbose_name = "configuración del sistema"
        verbose_name_plural = "configuración del sistema"

    def __str__(self) -> str:
        return f"Confianza {self.umbral_confianza:.2f} / Merma {self.umbral_merma:.1f}%"

    def save(self, *args, **kwargs):
        self.pk = 1  # registro único
        super().save(*args, **kwargs)

    @classmethod
    def actual(cls) -> "ConfiguracionSistema":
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
    ultimo_latido = models.DateTimeField(null=True, blank=True)
    ultimo_estado = models.CharField(max_length=20, blank=True, default="")

    class Meta:
        db_table = "disponibilidad_turno"
        verbose_name = "disponibilidad del turno"
        verbose_name_plural = "disponibilidad de turnos"

    def __str__(self) -> str:
        return f"Turno {self.turno_id}: {self.segundos_operativos:.0f} s operativos"


class DecisionCorrectiva(models.TextChoices):
    NORMALIZADA = "NORMALIZADA", "Línea normalizada tras ajuste de maquinaria"
    DETENCION = "DETENCION", "Detención preventiva y envío del lote a reproceso"


class MedidaCorrectiva(models.Model):
    """Registro de la medida aplicada por el Supervisor ante una merma crítica."""

    alerta = models.OneToOneField(Alerta, on_delete=models.PROTECT, related_name="medida_correctiva")
    usuario = models.ForeignKey(UsuarioRoles, on_delete=models.PROTECT)
    decision = models.CharField(max_length=20, choices=DecisionCorrectiva.choices)
    descripcion = models.TextField(max_length=1000)
    timestamp = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "medida_correctiva"
        verbose_name = "medida correctiva"
        verbose_name_plural = "medidas correctivas"
        ordering = ["-timestamp"]

    def __str__(self) -> str:
        return f"{self.get_decision_display()} ({self.timestamp:%d-%m %H:%M})"
