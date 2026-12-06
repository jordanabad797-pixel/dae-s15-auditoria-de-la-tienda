"""Team secret handling (task 5a). A secret is never written in the code: it comes from the environment."""
import os

from django.core.exceptions import ImproperlyConfigured

PLACEHOLDER = "CHANGE-ME"


def payment_key():
    """Payment provider key, read from the PAYMENT_API_KEY environment variable.

    There is no default: if it is missing, empty or still the .env.example placeholder, it fails
    with a clear error when used instead of carrying on with a wrong key. The message never
    includes the received value.
    """
    key = os.environ.get("PAYMENT_API_KEY", "").strip()
    if not key or key == PLACEHOLDER:
        raise ImproperlyConfigured(
            "Falta PAYMENT_API_KEY: defínela en el entorno (o en tu .env local, que no se sube al "
            "repositorio) con la clave que entrega el proveedor de pagos. Ver .env.example."
        )
    return key
