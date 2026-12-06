"""Payment provider key. Fix 6: it no longer lives in the code, it comes from the environment.

INCIDENT: the previous version of this file had the key written in it (see the git history). Even
when deleted here it remains in the history and in every clone or fork: it is treated as LEAKED and
ROTATED with the provider (see INFORME.md, "Incidente de la clave").
"""
import os

from django.core.exceptions import ImproperlyConfigured

PLACEHOLDER = "CHANGE-ME"


def payment_key():
    key = os.environ.get("PAYMENT_API_KEY", "").strip()
    if not key or key == PLACEHOLDER:
        raise ImproperlyConfigured(
            "Falta PAYMENT_API_KEY en el entorno (o en el .env local, que no se sube). Ver .env.example."
        )
    return key
