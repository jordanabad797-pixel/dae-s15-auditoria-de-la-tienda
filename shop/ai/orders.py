"""Pedidos escritos por la IA («el cliente manda los ítems y el total para ahorrar consultas»). Revísalos."""
from decimal import Decimal

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from shop.models import Order, OrderItem, Product
from shop.serializers import order_dict


class OrderListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        orders = Order.objects.filter(owner=request.user).prefetch_related("items").order_by("id")
        return Response([order_dict(o) for o in orders])

    def post(self, request):
        """Arreglo 3: del cliente solo se toman product y quantity; precio y total los decide el servidor."""
        raw = request.data.get("items")
        if not isinstance(raw, list) or not raw:
            raise ValidationError({"items": "debe ser una lista no vacía"})
        with transaction.atomic():
            order = Order.objects.create(owner=request.user)
            total = Decimal("0.00")
            for item in raw:
                product_id = item.get("product") if isinstance(item, dict) else None
                quantity = item.get("quantity") if isinstance(item, dict) else None
                if not all(isinstance(v, int) and not isinstance(v, bool) for v in (product_id, quantity)):
                    raise ValidationError({"items": "cada ítem necesita product y quantity enteros"})
                if not 1 <= quantity <= 20:
                    raise ValidationError({"items": "la cantidad debe estar entre 1 y 20"})
                product = Product.objects.select_for_update().filter(pk=product_id, is_active=True).first()
                if product is None:
                    raise ValidationError({"items": "producto inexistente"})
                if product.stock < quantity:
                    raise ValidationError({"items": f"sin stock suficiente de «{product.name}»"})
                # Antes: Decimal(item.get("price", product.price)) -> el cliente fijaba el precio.
                OrderItem.objects.create(order=order, product=product, quantity=quantity, unit_price=product.price)
                product.stock -= quantity
                product.save(update_fields=["stock"])
                total += product.price * quantity
            # Antes: Decimal(request.data.get("total", computed)) -> el cliente fijaba el total.
            order.total = total
            order.save(update_fields=["total"])
        return Response(order_dict(order), status=status.HTTP_201_CREATED)


class OrderDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        # Arreglo 4 (IDOR): el dueño va DENTRO de la consulta; ajeno e inexistente dan el mismo 404.
        order = get_object_or_404(Order.objects.prefetch_related("items"), pk=pk, owner=request.user)
        return Response(order_dict(order))
