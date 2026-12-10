"""Esquema del Anexo 8 (Tabla A7): ocho entidades y 56 atributos, más tres tablas auxiliares."""

import decimal
import uuid

import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models

import calidad.models


class Migration(migrations.Migration):
    initial = True

    dependencies: list = []

    operations = [
        migrations.CreateModel(
            name="Rol",
            fields=[
                ("id_rol", models.SmallAutoField(primary_key=True, serialize=False)),
                (
                    "nombre_rol",
                    models.CharField(
                        choices=[
                            ("Operario", "Operario"),
                            ("Supervisor de Calidad", "Supervisor de Calidad"),
                            ("Administrador", "Administrador"),
                        ],
                        max_length=30,
                        unique=True,
                    ),
                ),
                ("descripcion", models.CharField(blank=True, max_length=150, null=True)),
            ],
            options={
                "verbose_name": "rol",
                "verbose_name_plural": "roles",
                "db_table": "rol",
                "ordering": ["id_rol"],
            },
        ),
        migrations.CreateModel(
            name="Usuario",
            fields=[
                ("id_usuario", models.AutoField(primary_key=True, serialize=False)),
                (
                    "username",
                    models.CharField(
                        max_length=30,
                        unique=True,
                        validators=[
                            django.core.validators.RegexValidator(
                                "^[a-z0-9._-]+$",
                                "Use solo minúsculas, números, punto, guion o guion bajo, sin espacios.",
                            )
                        ],
                    ),
                ),
                ("nombre_completo", models.CharField(max_length=80)),
                ("password", models.CharField(db_column="password_hash", max_length=128)),
                ("activo", models.BooleanField(default=True)),
                ("fecha_creacion", models.DateTimeField(default=django.utils.timezone.now)),
                (
                    "id_rol",
                    models.ForeignKey(
                        db_column="id_rol",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="usuarios",
                        to="calidad.rol",
                    ),
                ),
            ],
            options={
                "verbose_name": "usuario",
                "verbose_name_plural": "usuarios",
                "db_table": "usuario",
                "ordering": ["username"],
            },
            managers=[
                ("objects", calidad.models.UsuarioManager()),
            ],
        ),
        migrations.CreateModel(
            name="ConfiguracionUmbral",
            fields=[
                ("id_config", models.AutoField(primary_key=True, serialize=False)),
                (
                    "umbral_confianza",
                    models.DecimalField(
                        decimal_places=3,
                        help_text="Puntaje mínimo de confianza para aceptar una detección (0 a 1).",
                        max_digits=4,
                        validators=[
                            django.core.validators.MinValueValidator(decimal.Decimal("0")),
                            django.core.validators.MaxValueValidator(decimal.Decimal("1")),
                        ],
                    ),
                ),
                (
                    "umbral_merma_pct",
                    models.DecimalField(
                        decimal_places=2,
                        default=decimal.Decimal("2.00"),
                        help_text="Umbral de la alerta acumulativa de merma, en porcentaje.",
                        max_digits=4,
                        validators=[
                            django.core.validators.MinValueValidator(decimal.Decimal("0")),
                            django.core.validators.MaxValueValidator(decimal.Decimal("99.99")),
                        ],
                    ),
                ),
                ("vigente_desde", models.DateTimeField(default=django.utils.timezone.now)),
                ("vigente", models.BooleanField(default=True)),
                (
                    "id_usuario",
                    models.ForeignKey(
                        db_column="id_usuario",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="configuraciones",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "configuración de umbrales",
                "verbose_name_plural": "configuraciones de umbrales",
                "db_table": "configuracion_umbral",
                "ordering": ["-vigente_desde"],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("vigente", True)),
                        fields=("vigente",),
                        name="una_config_vigente",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("umbral_confianza__gte", 0), ("umbral_confianza__lte", 1)),
                        name="umbral_confianza_rango",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("umbral_merma_pct__gte", 0),
                            ("umbral_merma_pct__lte", decimal.Decimal("99.99")),
                        ),
                        name="umbral_merma_rango",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="LoteTurno",
            fields=[
                ("id_turno", models.BigAutoField(primary_key=True, serialize=False)),
                (
                    "codigo_lote",
                    models.CharField(
                        max_length=20,
                        validators=[
                            django.core.validators.RegexValidator(
                                "^[A-Za-z0-9._/-]+$",
                                "Use letras, números, punto, guion o barra, sin espacios.",
                            )
                        ],
                    ),
                ),
                (
                    "nombre_turno",
                    models.CharField(
                        choices=[("Turno A", "Turno A"), ("Turno B", "Turno B")], max_length=20
                    ),
                ),
                ("fecha_inicio", models.DateTimeField(default=django.utils.timezone.now)),
                ("fecha_cierre", models.DateTimeField(blank=True, null=True)),
                (
                    "estado",
                    models.CharField(
                        choices=[("Abierto", "Abierto"), ("Cerrado", "Cerrado")],
                        default="Abierto",
                        max_length=10,
                    ),
                ),
                (
                    "merma_balanza_kg",
                    models.DecimalField(
                        blank=True,
                        decimal_places=2,
                        help_text="Merma pesada en la balanza de planta al cierre (KPI 4).",
                        max_digits=8,
                        null=True,
                        validators=[django.core.validators.MinValueValidator(decimal.Decimal("0"))],
                    ),
                ),
                (
                    "id_usuario",
                    models.ForeignKey(
                        db_column="id_usuario",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="turnos",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "id_config",
                    models.ForeignKey(
                        db_column="id_config",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="turnos",
                        to="calidad.configuracionumbral",
                    ),
                ),
            ],
            options={
                "verbose_name": "lote / turno",
                "verbose_name_plural": "lotes / turnos",
                "db_table": "lote_turno",
                "ordering": ["-fecha_inicio"],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            ("fecha_cierre__isnull", True),
                            ("fecha_cierre__gt", models.F("fecha_inicio")),
                            _connector="OR",
                        ),
                        name="cierre_posterior_inicio",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("estado", "Abierto"), ("fecha_cierre__isnull", True)),
                            models.Q(("estado", "Cerrado"), ("fecha_cierre__isnull", False)),
                            _connector="OR",
                        ),
                        name="estado_turno_coherente",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("merma_balanza_kg__isnull", True),
                            ("merma_balanza_kg__gte", 0),
                            _connector="OR",
                        ),
                        name="merma_balanza_no_negativa",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("estado", "Abierto")),
                        fields=("estado",),
                        name="un_turno_abierto",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="RegistroFilete",
            fields=[
                (
                    "id_filete",
                    models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False),
                ),
                (
                    "id_track",
                    models.IntegerField(
                        help_text="Identificador asignado por ByteTrack; único dentro del turno.",
                        validators=[django.core.validators.MinValueValidator(0)],
                    ),
                ),
                ("timestamp_captura", models.DateTimeField()),
                (
                    "resultado",
                    models.CharField(
                        choices=[("Conforme", "Conforme"), ("Defectuoso", "Defectuoso")], max_length=12
                    ),
                ),
                (
                    "clase_defecto",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("Hematoma", "Hematoma"),
                            ("Espina o agalla", "Espina o agalla"),
                            ("Anomalía de corte", "Anomalía de corte"),
                            ("Descoloración", "Descoloración"),
                        ],
                        max_length=30,
                        null=True,
                    ),
                ),
                (
                    "confianza_yolo",
                    models.DecimalField(
                        decimal_places=3,
                        max_digits=4,
                        validators=[
                            django.core.validators.MinValueValidator(decimal.Decimal("0")),
                            django.core.validators.MaxValueValidator(decimal.Decimal("1")),
                        ],
                    ),
                ),
                (
                    "id_turno",
                    models.ForeignKey(
                        db_column="id_turno",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="filetes",
                        to="calidad.loteturno",
                    ),
                ),
            ],
            options={
                "verbose_name": "registro de filete",
                "verbose_name_plural": "registros de filetes",
                "db_table": "registro_filete",
                "ordering": ["-timestamp_captura"],
                "indexes": [
                    models.Index(fields=["id_turno", "resultado"], name="filete_turno_resultado_idx")
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("id_turno", "id_track"), name="track_unico_por_turno"),
                    models.CheckConstraint(
                        condition=models.Q(("confianza_yolo__gte", 0), ("confianza_yolo__lte", 1)),
                        name="confianza_rango_valido",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("clase_defecto__isnull", True), ("resultado", "Conforme")),
                            models.Q(("clase_defecto__isnull", False), ("resultado", "Defectuoso")),
                            _connector="OR",
                        ),
                        name="clase_defecto_coherente",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="Alerta",
            fields=[
                ("id_alerta", models.BigAutoField(primary_key=True, serialize=False)),
                (
                    "tipo_alerta",
                    models.CharField(choices=[("Defecto", "Defecto"), ("Merma", "Merma")], max_length=10),
                ),
                (
                    "valor_detectado",
                    models.DecimalField(
                        decimal_places=2,
                        help_text=(
                            "Tasa de descarte del turno (%) en Merma o confianza de la detección (%) "
                            "en Defecto."
                        ),
                        max_digits=5,
                    ),
                ),
                (
                    "umbral_disparado",
                    models.DecimalField(
                        decimal_places=2, help_text="Umbral vigente superado, en porcentaje.", max_digits=5
                    ),
                ),
                (
                    "estado",
                    models.CharField(
                        choices=[("Activa", "Activa"), ("Atendida", "Atendida"), ("Cerrada", "Cerrada")],
                        default="Activa",
                        max_length=10,
                    ),
                ),
                ("timestamp_alerta", models.DateTimeField(default=django.utils.timezone.now)),
                (
                    "id_turno",
                    models.ForeignKey(
                        db_column="id_turno",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="alertas",
                        to="calidad.loteturno",
                    ),
                ),
                (
                    "id_filete",
                    models.ForeignKey(
                        blank=True,
                        db_column="id_filete",
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="alertas",
                        to="calidad.registrofilete",
                    ),
                ),
            ],
            options={
                "verbose_name": "alerta",
                "verbose_name_plural": "alertas",
                "db_table": "alerta",
                "ordering": ["-timestamp_alerta"],
                "indexes": [models.Index(fields=["id_turno", "tipo_alerta"], name="alerta_turno_tipo_idx")],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("id_filete__isnull", False), ("tipo_alerta", "Defecto")),
                            models.Q(("id_filete__isnull", True), ("tipo_alerta", "Merma")),
                            _connector="OR",
                        ),
                        name="filete_segun_tipo_alerta",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="MedidaCorrectiva",
            fields=[
                ("id_medida", models.BigAutoField(primary_key=True, serialize=False)),
                ("causa", models.CharField(max_length=200)),
                ("accion_aplicada", models.CharField(max_length=250)),
                (
                    "resultado",
                    models.CharField(
                        choices=[("Normalizada", "Normalizada"), ("Línea detenida", "Línea detenida")],
                        max_length=20,
                    ),
                ),
                ("fecha_registro", models.DateTimeField(default=django.utils.timezone.now)),
                (
                    "id_alerta",
                    models.OneToOneField(
                        db_column="id_alerta",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="medida_correctiva",
                        to="calidad.alerta",
                    ),
                ),
                (
                    "id_usuario",
                    models.ForeignKey(
                        db_column="id_usuario",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="medidas",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "medida correctiva",
                "verbose_name_plural": "medidas correctivas",
                "db_table": "medida_correctiva",
                "ordering": ["-fecha_registro"],
            },
        ),
        migrations.CreateModel(
            name="AuditoriaCambio",
            fields=[
                ("id_auditoria", models.BigAutoField(primary_key=True, serialize=False)),
                (
                    "entidad_afectada",
                    models.CharField(
                        choices=[
                            ("Configuracion_Umbral", "Configuracion_Umbral"),
                            ("Medida_Correctiva", "Medida_Correctiva"),
                            ("Lote_Turno", "Lote_Turno"),
                            ("Usuario", "Usuario"),
                            ("Rol", "Rol"),
                        ],
                        max_length=40,
                    ),
                ),
                ("id_registro", models.CharField(max_length=40)),
                (
                    "accion",
                    models.CharField(
                        choices=[("Crear", "Crear"), ("Modificar", "Modificar"), ("Desactivar", "Desactivar")],
                        max_length=10,
                    ),
                ),
                ("valor_anterior", models.JSONField(blank=True, null=True)),
                ("valor_nuevo", models.JSONField()),
                ("fecha_hora", models.DateTimeField(default=django.utils.timezone.now)),
                (
                    "id_usuario",
                    models.ForeignKey(
                        db_column="id_usuario",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="auditorias",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "auditoría de cambio",
                "verbose_name_plural": "auditoría de cambios",
                "db_table": "auditoria_cambio",
                "ordering": ["-fecha_hora", "-id_auditoria"],
                "indexes": [
                    models.Index(fields=["entidad_afectada", "fecha_hora"], name="auditoria_entidad_idx")
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("accion", "Crear"), _negated=True),
                            ("valor_anterior__isnull", True),
                            _connector="OR",
                        ),
                        name="crear_sin_valor_anterior",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="SeguimientoDefecto",
            fields=[
                (
                    "filete",
                    models.OneToOneField(
                        db_column="id_filete",
                        on_delete=django.db.models.deletion.PROTECT,
                        primary_key=True,
                        related_name="seguimiento",
                        serialize=False,
                        to="calidad.registrofilete",
                    ),
                ),
                (
                    "evidencia",
                    models.FileField(
                        blank=True,
                        default="",
                        help_text="Fotograma del filete con el defecto marcado (JPEG).",
                        upload_to=calidad.models.ruta_evidencia,
                    ),
                ),
                (
                    "latencia_ms",
                    models.FloatField(
                        blank=True,
                        help_text="KPI 2: captura en cámara hasta alerta en pantalla (ms).",
                        null=True,
                    ),
                ),
                ("retirado_en", models.DateTimeField(blank=True, null=True)),
                (
                    "tiempo_reaccion_ms",
                    models.FloatField(
                        blank=True,
                        help_text="Desde la alerta visual hasta la confirmación del retiro (ms).",
                        null=True,
                    ),
                ),
                (
                    "retirado_por",
                    models.ForeignKey(
                        blank=True,
                        db_column="retirado_por",
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="retiros",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "seguimiento de defecto",
                "verbose_name_plural": "seguimiento de defectos",
                "db_table": "seguimiento_defecto",
            },
        ),
        migrations.CreateModel(
            name="ParametroOperacion",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "min_filetes_merma",
                    models.PositiveIntegerField(
                        default=20, help_text="Filetes mínimos procesados antes de evaluar la tasa de merma."
                    ),
                ),
                (
                    "fuente_camara",
                    models.CharField(
                        choices=[("telefono", "Cámara del teléfono"), ("webcam", "Webcam del computador")],
                        default="telefono",
                        help_text="Cámara que usa el motor de visión.",
                        max_length=10,
                    ),
                ),
                (
                    "telefono_direccion",
                    models.CharField(
                        blank=True,
                        default="",
                        help_text=(
                            "Dirección del video de DroidCam en el teléfono, p. ej. http://192.168.0.10:4747/video"
                        ),
                        max_length=200,
                    ),
                ),
                ("actualizado_en", models.DateTimeField(auto_now=True)),
                (
                    "actualizado_por",
                    models.ForeignKey(
                        blank=True,
                        db_column="actualizado_por",
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "parámetros de operación",
                "verbose_name_plural": "parámetros de operación",
                "db_table": "parametro_operacion",
            },
        ),
        migrations.CreateModel(
            name="DisponibilidadTurno",
            fields=[
                (
                    "turno",
                    models.OneToOneField(
                        db_column="id_turno",
                        on_delete=django.db.models.deletion.CASCADE,
                        primary_key=True,
                        related_name="disponibilidad",
                        serialize=False,
                        to="calidad.loteturno",
                    ),
                ),
                ("segundos_operativos", models.FloatField(default=0.0)),
                ("desconexiones_camara", models.PositiveIntegerField(default=0)),
                ("ultimo_latido", models.DateTimeField(blank=True, null=True)),
                ("ultimo_estado", models.CharField(blank=True, default="", max_length=20)),
            ],
            options={
                "verbose_name": "disponibilidad del turno",
                "verbose_name_plural": "disponibilidad de turnos",
                "db_table": "disponibilidad_turno",
            },
        ),
    ]
