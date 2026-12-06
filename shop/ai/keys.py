"""Clave del proveedor de pagos. Arreglo 6: ya no vive en el código, llega del entorno.

INCIDENTE: la versión anterior de este archivo tenía la clave escrita (ver el historial de git). Aunque
se borre de aquí, sigue en el historial y en cualquier clon o fork: se trata como FILTRADA y se ROTA
con el proveedor (ver INFORME.md, «Incidente de la clave»).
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
