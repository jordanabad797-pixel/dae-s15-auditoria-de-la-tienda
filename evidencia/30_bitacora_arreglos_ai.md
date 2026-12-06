# Bitácora de arreglos de shop/ai (un fallo por commit)

Cada fila es la salida de `python manage.py gate --source ai --json` después del cambio indicado.

| Paso | Pruebas que fallan | Hallazgos | Veredicto (código) | Hallazgos que quedan |
|---|---|---|---|---|
| 0. Estado original | 15 | 10 | rechazar (1) | IDOR@GET /api/orders/<id>/, INYECCION@GET /api/products/?q=, INYECCION@shop/ai/catalog.py:18, PERMISO@POST /api/products/, PERMISO@POST /api/products/, PERMISO@api/products/, PRECIO@POST /api/orders/, SECRETO@shop/ai/keys.py:6, XSS@GET /api/products/<id>/reviews/, XSS@shop/ai/reviews.py:5 |
| 1. Permiso del catálogo (AllowAny → IsStaffOrReadOnly) | 13 | 7 | rechazar (1) | IDOR@GET /api/orders/<id>/, INYECCION@GET /api/products/?q=, INYECCION@shop/ai/catalog.py:30, PRECIO@POST /api/orders/, SECRETO@shop/ai/keys.py:6, XSS@GET /api/products/<id>/reviews/, XSS@shop/ai/reviews.py:5 |
| 2. Búsqueda: SQL con f-string → ORM (Q + icontains) | 11 | 5 | rechazar (1) | IDOR@GET /api/orders/<id>/, PRECIO@POST /api/orders/, SECRETO@shop/ai/keys.py:6, XSS@GET /api/products/<id>/reviews/, XSS@shop/ai/reviews.py:5 |
| 3. Pedido: precio y total del cliente → calculados en el servidor | 9 | 4 | rechazar (1) | IDOR@GET /api/orders/<id>/, SECRETO@shop/ai/keys.py:6, XSS@GET /api/products/<id>/reviews/, XSS@shop/ai/reviews.py:5 |
| 4. Detalle del pedido: sin filtro de dueño (IDOR) → filtra owner, 404 | 8 | 3 | rechazar (1) | SECRETO@shop/ai/keys.py:6, XSS@GET /api/products/<id>/reviews/, XSS@shop/ai/reviews.py:5 |
| 5. Reseñas: filtro safe sobre el comentario → autoescape | 4 | 1 | rechazar (1) | SECRETO@shop/ai/keys.py:6 |
| 6. Clave de pagos escrita en el código → variable de entorno | 0 | 0 | aceptar (0) | — |
