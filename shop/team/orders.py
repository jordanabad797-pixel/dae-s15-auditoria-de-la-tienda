"""Team orders (tasks 2 and 3). The server decides the price; each order belongs only to its owner."""
from decimal import Decimal

from django.db import transaction
from django.http import Http404
from rest_framework import permissions, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from shop.models import Order, OrderItem, Product
from shop.serializers import order_dict

MIN_QUANTITY = 1
MAX_QUANTITY = 20


def parse_items(raw):
    """Validate the shape of the list sent by the client and return [(product_id, quantity), ...].

    Only the id and the quantity are taken from the client: any "price" or "total" is dropped right here,
    so no client value that decides money ever reaches the order logic.
    """
    if not isinstance(raw, list) or not raw:
        raise ValidationError({"items": "debe ser una lista no vacía de {product, quantity}"})
    parsed = []
    for position, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            raise ValidationError({"items": f"el ítem {position} no es un objeto"})
        product_id, quantity = item.get("product"), item.get("quantity")
        # bool is a subclass of int in Python: it is excluded so true/false do not count as 1/0.
        if not all(isinstance(v, int) and not isinstance(v, bool) for v in (product_id, quantity)):
            raise ValidationError({"items": f"el ítem {position} necesita product y quantity enteros"})
        if not MIN_QUANTITY <= quantity <= MAX_QUANTITY:
            raise ValidationError({"items": f"la cantidad del ítem {position} debe estar entre "
                                            f"{MIN_QUANTITY} y {MAX_QUANTITY}"})
        parsed.append((product_id, quantity))
    return parsed


class OrderListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        orders = Order.objects.filter(owner=request.user).prefetch_related("items").order_by("id")
        return Response([order_dict(o) for o in orders])

    def post(self, request):
        """Create request.user's order with prices and total computed on the server.

        Everything runs in one transaction: if an item fails (missing, retired or out-of-stock product),
        the ValidationError rolls back the order, the items already created and the stock already taken.
        """
        items = parse_items(request.data.get("items"))
        with transaction.atomic():
            order = Order.objects.create(owner=request.user)
            total = Decimal("0.00")
            for product_id, quantity in items:
                # select_for_update locks the row until the transaction ends (on databases that support
                # it): two concurrent purchases cannot sell the same stock twice.
                product = (Product.objects.select_for_update()
                           .filter(pk=product_id, is_active=True).first())
                if product is None:
                    raise ValidationError({"items": f"el producto {product_id} no existe o no está a la venta"})
                if product.stock < quantity:
                    raise ValidationError({"items": f"no hay stock suficiente de «{product.name}»"})
                OrderItem.objects.create(order=order, product=product, quantity=quantity, unit_price=product.price)
                product.stock -= quantity
                product.save(update_fields=["stock"])
                total += product.price * quantity
            order.total = total
            order.save(update_fields=["total"])
        return Response(order_dict(order), status=status.HTTP_201_CREATED)


class OrderDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        """Order `pk` only if it belongs to request.user.

        The owner filter goes INSIDE the query: someone else's order and a missing one give the same
        404, so whoever tries numbers cannot learn which orders exist (a 403 would confirm it).
        """
        order = (Order.objects.filter(pk=pk, owner=request.user)
                 .prefetch_related("items").first())
        if order is None:
            raise Http404("Pedido no encontrado.")
        return Response(order_dict(order))
