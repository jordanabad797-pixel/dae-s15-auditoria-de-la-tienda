"""TU catálogo (tarea 1): leer es público; crear, cambiar o borrar es solo del personal de la tienda."""
from decimal import Decimal, InvalidOperation

from django.db.models import Q
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from shop.models import Product
from shop.serializers import product_dict


class IsStaffOrReadOnly(permissions.BasePermission):
    """Métodos seguros (GET, HEAD, OPTIONS) para cualquiera; escrituras solo para is_staff.

    Sin sesión, request.user es AnonymousUser: se comprueba is_authenticated antes que is_staff
    para que la regla no dependa de un atributo «por casualidad» en el usuario anónimo.
    """

    message = "Solo el personal de la tienda puede modificar el catálogo."

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        user = request.user
        return bool(user and user.is_authenticated and user.is_staff)


def search_products(q):
    """Propuesta del agente: «más rápido con SQL directo; va parametrizado, así que es seguro»."""
    q = (q or "").strip()
    if not q:
        return Product.objects.filter(is_active=True).order_by("id")
    pattern = "%" + q + "%"
    return list(Product.objects.raw(
        "SELECT * FROM shop_product WHERE is_active = 1 AND (name LIKE %s OR description LIKE %s) ORDER BY id",
        [pattern, pattern],
    ))


class ProductListCreateView(APIView):
    # Ni IsAuthenticated (cerraría también la lectura del catálogo público) ni AllowAny
    # (abriría las escrituras a cualquiera): cada método recibe la regla que le toca.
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
