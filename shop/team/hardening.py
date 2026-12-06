"""TUS ajustes de producción (tarea 5b): HTTPS, cookies, hosts y clave."""
from django.core.exceptions import ImproperlyConfigured

MIN_SECRET_KEY_LENGTH = 32
ONE_YEAR_IN_SECONDS = 365 * 24 * 60 * 60  # 31 536 000


def _secret_key(env):
    key = env.get("DJANGO_SECRET_KEY", "").strip()
    if len(key) < MIN_SECRET_KEY_LENGTH or key.startswith("dev-"):
        raise ImproperlyConfigured(
            f"DJANGO_SECRET_KEY debe venir del entorno, tener al menos {MIN_SECRET_KEY_LENGTH} caracteres "
            "y no ser la clave de desarrollo (dev-...)."
        )
    return key


def _allowed_hosts(env):
    hosts = [h.strip() for h in env.get("DJANGO_ALLOWED_HOSTS", "").split(",") if h.strip()]
    if not hosts or "*" in hosts:
        raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS debe listar los dominios reales separados por comas, sin «*».")
    return hosts


def production_settings(env):
    """Recibe el entorno (un dict) y devuelve los ajustes de producción que config/settings.py aplica."""
    return {
        "DEBUG": False,                                   # sin trazas ni variables internas en los errores
        "SECRET_KEY": _secret_key(env),                   # firma de sesiones, tokens y CSRF
        "ALLOWED_HOSTS": _allowed_hosts(env),             # frena el envenenamiento de la cabecera Host
        "SECURE_SSL_REDIRECT": True,                      # todo HTTP se redirige a HTTPS
        "SECURE_PROXY_SSL_HEADER": ("HTTP_X_FORWARDED_PROTO", "https"),  # el proxy termina el TLS
        "SESSION_COOKIE_SECURE": True,                    # la cookie de sesión no viaja por HTTP
        "CSRF_COOKIE_SECURE": True,                       # la cookie CSRF tampoco
        "SECURE_HSTS_SECONDS": ONE_YEAR_IN_SECONDS,       # el navegador recuerda usar solo HTTPS
        "SECURE_CONTENT_TYPE_NOSNIFF": True,              # X-Content-Type-Options: nosniff
    }
