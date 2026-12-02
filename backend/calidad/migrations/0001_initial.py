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
            name="UsuarioRoles",
            fields=[
                ("id_usuario", models.AutoField(primary_key=True, serialize=False)),
                ("username", models.CharField(max_length=150, unique=True)),
                ("password", models.CharField(db_column="password_hash", max_length=128)),
                (
                    "rol",
                    models.CharField(
                        choices=[
                            ("OPERARIO", "Operario"),
                            ("SUPERVISOR", "Supervisor de Calidad"),
                            ("ADMINISTRADOR", "Administrador"),
                        ],
                        default="OPERARIO",
                        max_length=20,
                    ),
                ),
                ("fecha_creacion", models.DateField(default=django.utils.timezone.localdate)),
                ("activo", models.BooleanField(default=True)),
            ],
            options={
                "verbose_name": "usuario",
                "verbose_name_plural": "usuarios y roles",
                "db_table": "usuario_roles",
                "ordering": ["username"],
            },
            managers=[
                ("objects", calidad.models.UsuarioRolesManager()),
            ],
        ),
        migrations.CreateModel(
            name="LoteTurno",
            fields=[
                ("id_turno", models.BigAutoField(primary_key=True, serialize=False)),
                ("fecha_inicio", models.DateTimeField(default=django.utils.timezone.now)),
                ("fecha_cierre", models.DateTimeField(blank=True, null=True)),
                ("nombre_turno", models.CharField(max_length=60)),
                ("total_filetes", models.IntegerField(default=0)),
                (
                    "id_usuario",
                    models.ForeignKey(
                        db_column="id_usuario",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="turnos",
                        to=settings.AUTH_USER_MODEL,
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
                        condition=models.Q(("total_filetes__gte", 0)),
                        name="total_filetes_no_negativo",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="RegistroFilete",
            fields=[
                (
                    "id_filete",
                    models.UUIDField(
                        default=uuid.uuid4, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("timestamp_captura", models.DateTimeField()),
                (
                    "resultado",
                    models.CharField(
                        choices=[("Conforme", "Conforme"), ("Defectuoso", "Defectuoso")],
                        max_length=20,
                    ),
                ),
                (
                    "clase_defecto",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("Hematoma", "Hematoma o mancha de sangre > 5 mm"),
                            ("Espina", "Restos de espinas o agallas"),
                            ("Anomalia de corte", "Anomalía de corte o deformación física"),
                            ("Descoloracion", "Descoloración o manchas de piel"),
                        ],
                        max_length=30,
                        null=True,
                    ),
                ),
                (
                    "confianza_yolo",
                    models.FloatField(
                        validators=[
                            django.core.validators.MinValueValidator(0.0),
                            django.core.validators.MaxValueValidator(1.0),
                        ]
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
                    models.Index(
                        fields=["id_turno", "resultado"], name="filete_turno_resultado_idx"
                    )
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("confianza_yolo__gte", 0.0), ("confianza_yolo__lte", 1.0)),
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
                    models.CharField(
                        choices=[
                            ("Defecto Unitario", "Defecto Unitario"),
                            ("Merma Critica", "Merma Crítica"),
                            ("Ajuste de Umbral", "Ajuste de Umbral"),
                            ("Falla de Camara", "Falla de Cámara"),
                        ],
                        max_length=30,
                    ),
                ),
                ("umbral_disparado", models.FloatField()),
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
                    "id_usuario",
                    models.ForeignKey(
                        blank=True,
                        db_column="id_usuario",
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="alertas",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "alerta",
                "verbose_name_plural": "alertas",
                "db_table": "alerta",
                "ordering": ["-timestamp_alerta"],
                "indexes": [
                    models.Index(fields=["id_turno", "tipo_alerta"], name="alerta_turno_tipo_idx")
                ],
            },
        ),
        migrations.CreateModel(
            name="ConfiguracionSistema",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "umbral_confianza",
                    models.FloatField(
                        default=0.5,
                        help_text="Confianza mínima de YOLOv8 para considerar un defecto (0-1).",
                        validators=[
                            django.core.validators.MinValueValidator(0.05),
                            django.core.validators.MaxValueValidator(0.99),
                        ],
                    ),
                ),
                (
                    "umbral_merma",
                    models.FloatField(
                        default=2.0,
                        help_text="Porcentaje de merma del turno que dispara la alerta crítica.",
                        validators=[
                            django.core.validators.MinValueValidator(0.1),
                            django.core.validators.MaxValueValidator(50.0),
                        ],
                    ),
                ),
                (
                    "min_filetes_merma",
                    models.PositiveIntegerField(
                        default=20,
                        help_text="Filetes mínimos procesados antes de evaluar la tasa de merma.",
                    ),
                ),
                ("actualizado_en", models.DateTimeField(auto_now=True)),
                (
                    "actualizado_por",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "configuración del sistema",
                "verbose_name_plural": "configuración del sistema",
                "db_table": "configuracion_sistema",
            },
        ),
        migrations.CreateModel(
            name="MedidaCorrectiva",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "decision",
                    models.CharField(
                        choices=[
                            ("NORMALIZADA", "Línea normalizada tras ajuste de maquinaria"),
                            ("DETENCION", "Detención preventiva y envío del lote a reproceso"),
                        ],
                        max_length=20,
                    ),
                ),
                ("descripcion", models.TextField(max_length=1000)),
                ("timestamp", models.DateTimeField(default=django.utils.timezone.now)),
                (
                    "alerta",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="medida_correctiva",
                        to="calidad.alerta",
                    ),
                ),
                (
                    "usuario",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL
                    ),
                ),
            ],
            options={
                "verbose_name": "medida correctiva",
                "verbose_name_plural": "medidas correctivas",
                "db_table": "medida_correctiva",
                "ordering": ["-timestamp"],
            },
        ),
    ]
