"""TUS pedidos (tareas 2 y 3). El servidor decide el precio; cada pedido es solo de su dueño."""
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
    """Valida la forma de la lista que manda el cliente y devuelve [(product_id, quantity), ...].

    Del cliente solo se toman el id y la cantidad: cualquier "price" o "total" se ignora aquí mismo,
    así ningún dato que decide dinero llega a la lógica del pedido.
    """
    if not isinstance(raw, list) or not raw:
        raise ValidationError({"items": "debe ser una lista no vacía de {product, quantity}"})
    parsed = []
    for position, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            raise ValidationError({"items": f"el ítem {position} no es un objeto"})
        product_id, quantity = item.get("product"), item.get("quantity")
        # bool es subclase de int en Python: se excluye para que true/false no cuenten como 1/0.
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
        """Crea el pedido de request.user con precios y total calculados en el servidor.

        Todo ocurre en una transacción: si un ítem falla (producto inexistente, retirado o sin stock),
        la ValidationError deshace el pedido, los ítems ya creados y el stock ya descontado.
        """
        items = parse_items(request.data.get("items"))
        with transaction.atomic():
            order = Order.objects.create(owner=request.user)
            total = Decimal("0.00")
            for product_id, quantity in items:
                # select_for_update bloquea la fila hasta el final de la transacción (en bases que lo
                # soportan): dos compras simultáneas no pueden vender el mismo stock dos veces.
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
        """El pedido `pk` solo si es de request.user.

        El filtro por dueño va DENTRO de la consulta: un pedido ajeno y uno inexistente dan el mismo
        404, así quien prueba números no puede saber qué pedidos existen (un 403 se lo confirmaría).
        """
        order = (Order.objects.filter(pk=pk, owner=request.user)
                 .prefetch_related("items").first())
        if order is None:
            raise Http404("Pedido no encontrado.")
        return Response(order_dict(order))
