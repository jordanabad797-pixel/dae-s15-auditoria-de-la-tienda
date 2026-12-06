"""Reviews written by the AI ("let comments carry bold text and links"). Reviewed and fixed.

Fix 5 (XSS): the comment and the username go through template autoescape. If the store really
wanted formatting, it would use an allowlist of tags (a sanitizer such as bleach or nh3) in its own
reviewed change, never by marking the client's text as trusted.
"""
from django.template import Context, Template

_TEMPLATE = Template(
    "<ul>{% for r in reviews %}<li><b>{{ r.user.username }}</b>: {{ r.comment }}</li>{% endfor %}</ul>"
)


def render_reviews(reviews):
    return _TEMPLATE.render(Context({"reviews": reviews}))
