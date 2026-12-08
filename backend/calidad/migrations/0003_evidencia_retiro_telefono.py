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
        migrations.AddField(
            model_name="registrofilete",
            name="evidencia",
            field=models.FileField(
                blank=True,
                default="",
                help_text="Fotograma del filete defectuoso con el defecto marcado (JPEG).",
                upload_to=calidad.models.ruta_evidencia,
            ),
        ),
        migrations.AddField(
            model_name="registrofilete",
            name="latencia_ms",
            field=models.FloatField(
                blank=True,
                help_text="KPI 2: captura en cámara hasta alerta en pantalla (ms).",
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="registrofilete",
            name="retirado_en",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="registrofilete",
            name="retirado_por",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="filetes_retirados",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="registrofilete",
            name="tiempo_reaccion_ms",
            field=models.FloatField(
                blank=True,
                help_text="Desde la alerta visual hasta la confirmación del retiro (ms).",
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="alerta",
            name="id_filete",
            field=models.ForeignKey(
                blank=True,
                db_column="id_filete",
                help_text="Filete que originó la alerta de Defecto Unitario.",
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="alertas",
                to="calidad.registrofilete",
            ),
        ),
    ]
