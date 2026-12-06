"""Team catalog (task 1): reading is public; creating, changing or deleting is for store staff only."""
from decimal import Decimal, InvalidOperation

from django.db.models import Q
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from shop.models import Product
from shop.serializers import product_dict


class IsStaffOrReadOnly(permissions.BasePermission):
    """Safe methods (GET, HEAD, OPTIONS) for anyone; writes only for is_staff.

    Without a session request.user is AnonymousUser: is_authenticated is checked before is_staff
    so the rule never depends on an attribute the anonymous user happens to have.
    """

    message = "Solo el personal de la tienda puede modificar el catálogo."

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        user = request.user
        return bool(user and user.is_authenticated and user.is_staff)


def search_products(q):
    """Products on sale whose name or description contains `q`, case-insensitive.

    Uses the ORM: `icontains` sends `q` as a query parameter (never glued into the SQL) and also
    escapes the LIKE wildcards % and _. The is_active filter ALWAYS applies, with or without `q`.
    """
    products = Product.objects.filter(is_active=True)
    q = (q or "").strip()
    if q:
        products = products.filter(Q(name__icontains=q) | Q(description__icontains=q))
    return products.order_by("id")


class ProductListCreateView(APIView):
    # Neither IsAuthenticated (it would also close reading the public catalog) nor AllowAny
    # (it would open writes to anyone): each method gets the rule it needs.
    permission_classes = [IsStaffOrReadOnly]

    def get(self, request):
        return Response([product_dict(p) for p in search_products(request.query_params.get("q", ""))])

    def post(self, request):
        name = str(request.data.get("name", "")).strip()
        try:
            price = Decimal(str(request.data.get("price")))
            stock = int(request.data.get("stock", 0))
        except (InvalidOperation, ValueError, TypeError):
            return Response({"detail": "price y stock deben ser números"}, status=status.HTTP_400_BAD_REQUEST)
        if not name or not price.is_finite() or price <= 0 or stock < 0:
            return Response({"detail": "datos inválidos"}, status=status.HTTP_400_BAD_REQUEST)
        product = Product.objects.create(
            name=name, description=str(request.data.get("description", "")), price=price, stock=stock
        )
        return Response(product_dict(product), status=status.HTTP_201_CREATED)
