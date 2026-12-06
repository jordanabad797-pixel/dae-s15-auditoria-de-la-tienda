"""TU manejo de secretos (tarea 5a). Un secreto no se escribe en el código: llega del entorno."""
import os

from django.core.exceptions import ImproperlyConfigured

PLACEHOLDER = "CHANGE-ME"


def payment_key():
    """Clave del proveedor de pagos, leída de la variable de entorno PAYMENT_API_KEY.

    No hay valor por defecto: si falta, está vacía o sigue siendo el marcador de .env.example, se
    falla con un error claro al usarla en vez de seguir con una clave equivocada. El mensaje nunca
    incluye el valor recibido.
    """
    key = os.environ.get("PAYMENT_API_KEY", "").strip()
    if not key or key == PLACEHOLDER:
        raise ImproperlyConfigured(
            "Falta PAYMENT_API_KEY: defínela en el entorno (o en tu .env local, que no se sube al "
            "repositorio) con la clave que entrega el proveedor de pagos. Ver .env.example."
        )
    return key
