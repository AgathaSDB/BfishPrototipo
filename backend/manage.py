#!/usr/bin/env python
"""Utilidad de administración de Django para el Sistema Bfish."""

import os
import sys


def main():
    if sys.platform == "win32":
        # Twisted (Daphne) requiere un bucle de eventos selector en Windows.
        import asyncio

        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "bfish.settings")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
