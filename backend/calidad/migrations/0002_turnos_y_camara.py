from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("calidad", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="loteturno",
            name="nombre_turno",
            field=models.CharField(
                choices=[("Turno A", "Turno A"), ("Turno B", "Turno B")], max_length=60
            ),
        ),
        migrations.AddField(
            model_name="configuracionsistema",
            name="fuente_camara",
            field=models.CharField(
                choices=[("iphone", "Cámara del iPhone"), ("webcam", "Webcam del computador")],
                default="iphone",
                help_text="Cámara que usa el motor de visión.",
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name="configuracionsistema",
            name="iphone_direccion",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Dirección del video de DroidCam, p. ej. http://192.168.0.10:4747/video",
                max_length=200,
            ),
        ),
    ]
