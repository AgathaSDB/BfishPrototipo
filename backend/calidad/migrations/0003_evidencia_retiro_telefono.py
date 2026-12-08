import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import calidad.models


def iphone_a_telefono(apps, schema_editor):
    Config = apps.get_model("calidad", "ConfiguracionSistema")
    Config.objects.filter(fuente_camara="iphone").update(fuente_camara="telefono")


def telefono_a_iphone(apps, schema_editor):
    Config = apps.get_model("calidad", "ConfiguracionSistema")
    Config.objects.filter(fuente_camara="telefono").update(fuente_camara="iphone")


class Migration(migrations.Migration):
    dependencies = [
        ("calidad", "0002_turnos_y_camara"),
    ]

    operations = [
        migrations.RenameField(
            model_name="configuracionsistema",
            old_name="iphone_direccion",
            new_name="telefono_direccion",
        ),
        migrations.AlterField(
            model_name="configuracionsistema",
            name="telefono_direccion",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Dirección del video de DroidCam en el teléfono, p. ej. http://192.168.0.10:4747/video",
                max_length=200,
            ),
        ),
        migrations.AlterField(
            model_name="configuracionsistema",
            name="fuente_camara",
            field=models.CharField(
                choices=[("telefono", "Cámara del teléfono"), ("webcam", "Webcam del computador")],
                default="telefono",
                help_text="Cámara que usa el motor de visión.",
                max_length=10,
            ),
        ),
        migrations.RunPython(iphone_a_telefono, telefono_a_iphone),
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
                    "alerta",
                    models.OneToOneField(
                        blank=True,
                        db_column="id_alerta",
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="seguimiento",
                        to="calidad.alerta",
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
