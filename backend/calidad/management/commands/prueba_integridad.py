"""CP-02 (caja blanca): integridad referencial de la base de datos.

Para cada llave foránea de la aplicación `calidad` cuenta los registros
huérfanos (valor de FK sin fila en la tabla referenciada) y, en PostgreSQL,
lista las restricciones FOREIGN KEY declaradas en el catálogo.
"""

from pathlib import Path

from django.apps import apps
from django.core.management.base import BaseCommand
from django.db import connection


class Command(BaseCommand):
    help = "Verifica la integridad referencial (registros huérfanos por llave foránea)."

    def add_arguments(self, parser):
        parser.add_argument("--salida", default="evidencias/CP-02")

    def handle(self, *args, **op):
        salida = Path(op["salida"])
        salida.mkdir(parents=True, exist_ok=True)
        lineas = [f"Motor: {connection.vendor} {connection.settings_dict['NAME']}", ""]
        lineas.append("tabla.columna -> tabla_referenciada | filas | huerfanos")
        total_huerfanos = 0
        q = connection.ops.quote_name
        for modelo in apps.get_app_config("calidad").get_models():
            for campo in modelo._meta.concrete_fields:
                if not campo.is_relation or campo.related_model is None:
                    continue
                hija, col = modelo._meta.db_table, campo.column
                padre = campo.related_model._meta.db_table
                pk = campo.target_field.column
                # Nombres de tabla y columna tomados de los modelos y citados con quote_name.
                sql_total = f"SELECT COUNT(*) FROM {q(hija)} WHERE {q(col)} IS NOT NULL"  # noqa: S608
                union = f"{q(hija)} h LEFT JOIN {q(padre)} p ON h.{q(col)} = p.{q(pk)}"
                filtro = f"h.{q(col)} IS NOT NULL AND p.{q(pk)} IS NULL"
                sql_huerfanos = f"SELECT COUNT(*) FROM {union} WHERE {filtro}"  # noqa: S608
                with connection.cursor() as cursor:
                    cursor.execute(sql_total)
                    filas = cursor.fetchone()[0]
                    cursor.execute(sql_huerfanos)
                    huerfanos = cursor.fetchone()[0]
                total_huerfanos += huerfanos
                lineas.append(f"{hija}.{col} -> {padre} | {filas} | {huerfanos}")
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT conrelid::regclass, conname, pg_get_constraintdef(oid) FROM pg_constraint "
                    "WHERE contype = 'f' AND connamespace = 'public'::regnamespace ORDER BY 1, 2"
                )
                restricciones = cursor.fetchall()
            lineas += ["", f"Restricciones FOREIGN KEY declaradas en PostgreSQL: {len(restricciones)}"]
            lineas += [f"  {t} {n}: {d}" for t, n, d in restricciones]
        lineas += ["", f"Total de registros huérfanos: {total_huerfanos}"]
        lineas.append(
            f"Resultado: {'SIN ERRORES DE CLAVE FORÁNEA' if total_huerfanos == 0 else 'CON HUÉRFANOS'}"
        )
        (salida / "integridad_referencial.txt").write_text("\n".join(lineas) + "\n", encoding="utf-8")
        self.stdout.write("\n".join(lineas))
