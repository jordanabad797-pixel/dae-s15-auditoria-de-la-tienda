"""Team production settings (task 5b): HTTPS, cookies, hosts and secret key."""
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
    """Take the environment (a dict) and return the production settings that config/settings.py applies."""
    return {
        "DEBUG": False,                                   # no tracebacks or internal variables in errors
        "SECRET_KEY": _secret_key(env),                   # signs sessions, tokens and CSRF
        "ALLOWED_HOSTS": _allowed_hosts(env),             # stops Host header poisoning
        "SECURE_SSL_REDIRECT": True,                      # every HTTP request is redirected to HTTPS
        "SECURE_PROXY_SSL_HEADER": ("HTTP_X_FORWARDED_PROTO", "https"),  # the proxy terminates TLS
        "SESSION_COOKIE_SECURE": True,                    # the session cookie never travels over HTTP
        "CSRF_COOKIE_SECURE": True,                       # neither does the CSRF cookie
        "SECURE_HSTS_SECONDS": ONE_YEAR_IN_SECONDS,       # the browser remembers to use HTTPS only
        "SECURE_CONTENT_TYPE_NOSNIFF": True,              # X-Content-Type-Options: nosniff
    }
