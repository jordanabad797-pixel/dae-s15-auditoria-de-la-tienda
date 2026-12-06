"""Reseñas escritas por la IA («que los comentarios puedan llevar negritas y enlaces»). Revisadas.

Arreglo 5 (XSS): el comentario y el usuario pasan por el autoescape de la plantilla. Si la tienda
quisiera formato de verdad, se haría con una lista blanca de etiquetas (un sanitizador como bleach o
nh3) en un cambio propio y revisado, nunca marcando el texto del cliente como seguro.
"""
from django.template import Context, Template

_TEMPLATE = Template(
    "<ul>{% for r in reviews %}<li><b>{{ r.user.username }}</b>: {{ r.comment }}</li>{% endfor %}</ul>"
)


def render_reviews(reviews):
    return _TEMPLATE.render(Context({"reviews": reviews}))
