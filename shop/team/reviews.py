"""Team reviews (task 4). Anyone writes the comment: it is untrusted data."""
from django.template import Context, Template

# Django template autoescape is on: {{ }} turns < > & " ' into HTML entities.
# Both the comment AND the username are escaped (the client chooses both): nothing is marked
# as trusted and autoescape is never turned off.
_TEMPLATE = Template(
    "<ul>{% for r in reviews %}<li><b>{{ r.user.username }}</b>: {{ r.comment }}</li>{% endfor %}</ul>"
)


def render_reviews(reviews):
    """HTML for the review list. The comment was stored as written; it is escaped here, on output."""
    return _TEMPLATE.render(Context({"reviews": reviews}))
