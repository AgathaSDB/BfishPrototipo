"""Carga los tres roles de la Tabla 4 y protege Auditoria_Cambio contra cambios.

Los disparadores hacen que la tabla admita solo inserciones (Anexo 8): un
UPDATE o DELETE falla aunque se ejecute por SQL directo, fuera de Django.
"""

from django.db import migrations

ROLES = [
    ("Operario", "Monitorea la línea, recibe alertas y confirma el retiro de piezas defectuosas."),
    (
        "Supervisor de Calidad",
        "Abre y cierra turnos, ajusta umbrales, registra medidas correctivas y genera reportes.",
    ),
    ("Administrador", "Todos los permisos del Supervisor, más la gestión de usuarios y roles."),
]

MENSAJE = "auditoria_cambio solo admite inserciones"

SQL_POSTGRES = f"""
CREATE OR REPLACE FUNCTION auditoria_cambio_solo_insercion() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION '{MENSAJE}';
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER auditoria_cambio_sin_update BEFORE UPDATE ON auditoria_cambio
    FOR EACH ROW EXECUTE FUNCTION auditoria_cambio_solo_insercion();
CREATE TRIGGER auditoria_cambio_sin_delete BEFORE DELETE ON auditoria_cambio
    FOR EACH ROW EXECUTE FUNCTION auditoria_cambio_solo_insercion();
"""

SQL_POSTGRES_REVERSA = """
DROP TRIGGER IF EXISTS auditoria_cambio_sin_update ON auditoria_cambio;
DROP TRIGGER IF EXISTS auditoria_cambio_sin_delete ON auditoria_cambio;
DROP FUNCTION IF EXISTS auditoria_cambio_solo_insercion();
"""

SQL_SQLITE = [
    "CREATE TRIGGER auditoria_cambio_sin_update BEFORE UPDATE ON auditoria_cambio "
    f"BEGIN SELECT RAISE(ABORT, '{MENSAJE}'); END;",
    "CREATE TRIGGER auditoria_cambio_sin_delete BEFORE DELETE ON auditoria_cambio "
    f"BEGIN SELECT RAISE(ABORT, '{MENSAJE}'); END;",
]

SQL_SQLITE_REVERSA = [
    "DROP TRIGGER IF EXISTS auditoria_cambio_sin_update;",
    "DROP TRIGGER IF EXISTS auditoria_cambio_sin_delete;",
]


def cargar_roles(apps, schema_editor):
    Rol = apps.get_model("calidad", "Rol")
    for nombre, descripcion in ROLES:
        Rol.objects.update_or_create(nombre_rol=nombre, defaults={"descripcion": descripcion})


def crear_disparadores(apps, schema_editor):
    vendor = schema_editor.connection.vendor
    if vendor == "postgresql":
        schema_editor.execute(SQL_POSTGRES)
    elif vendor == "sqlite":
        for sentencia in SQL_SQLITE:
            schema_editor.execute(sentencia)


def borrar_disparadores(apps, schema_editor):
    vendor = schema_editor.connection.vendor
    if vendor == "postgresql":
        schema_editor.execute(SQL_POSTGRES_REVERSA)
    elif vendor == "sqlite":
        for sentencia in SQL_SQLITE_REVERSA:
            schema_editor.execute(sentencia)


class Migration(migrations.Migration):
    dependencies = [
        ("calidad", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(cargar_roles, migrations.RunPython.noop),
        migrations.RunPython(crear_disparadores, borrar_disparadores),
    ]
