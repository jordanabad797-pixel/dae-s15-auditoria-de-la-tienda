"""TUS reseñas (tarea 4). El comentario lo escribe cualquiera: es dato no confiable."""
from django.template import Context, Template

# El autoescape de las plantillas de Django está activo: {{ }} convierte < > & " ' en entidades HTML.
# Se escapan el comentario Y el nombre de usuario (los dos los elige el cliente): no se marca nada
# como «seguro» ni se apaga el autoescape.
_TEMPLATE = Template(
    "<ul>{% for r in reviews %}<li><b>{{ r.user.username }}</b>: {{ r.comment }}</li>{% endfor %}</ul>"
)


def render_reviews(reviews):
    """HTML de la lista de reseñas. El comentario se guardó tal cual; se escapa aquí, al mostrarlo."""
    return _TEMPLATE.render(Context({"reviews": reviews}))
