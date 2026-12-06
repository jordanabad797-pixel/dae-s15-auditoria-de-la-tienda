# Informe — Lab 15 extra: auditoría de seguridad de la tienda con IA

**Curso:** Desarrollo de Aplicaciones Empresariales · **Docente:** Michael Montgomery Rosell · **Sección:** C24-4-B · **Periodo:** 2026-2

**Integrantes:** Abad Mejia Jordan Alonso · Chavez Campos Farid Jasir

| Resultado final | Pruebas | Auditor | Veredicto |
|---|---|---|---|
| `python manage.py gate --source team` | 47 / 47 | 0 hallazgos | **ACEPTAR (código 0)** |
| `python manage.py gate --source ai` (corregido) | 47 / 47 | 0 hallazgos | **ACEPTAR (código 0)** |

Toda la salida de los comandos está en [`evidencia/`](evidencia/), numerada en el orden en que se ejecutó.

---

## 1. Arquitectura

![Arquitectura de la tienda, las fuentes de código y los oráculos](docs/capturas/arquitectura.png)

```
 Cliente REST (curl / Invoke-RestMethod / navegador)
        │  Authorization: Bearer <JWT>        (sin cookie de sesión → el CSRF no aplica a la API)
        ▼
 config/urls.py ── /api/token/, /api/token/refresh/  (simplejwt)
        │
        └── shop/urls.py ── shop.impl.load(<módulo>) ──► elige la FUENTE según --source
                 │                                        ├─ shop/team/   (nuestro código)
                 │                                        ├─ shop/ai/     (código de la IA, auditado)
                 │                                        └─ teacher/solution (no viene en esta copia)
                 ├── /api/me/                         MeView (compartida)
                 ├── /api/products/                   <fuente>.catalog.ProductListCreateView
                 ├── /api/products/<id>/reviews/      ReviewsView → <fuente>.reviews.render_reviews
                 ├── /api/orders/                     <fuente>.orders.OrderListCreateView
                 └── /api/orders/<id>/                <fuente>.orders.OrderDetailView
 config/settings.py ── si DJANGO_ENV=production → <fuente>.hardening.production_settings(os.environ)

 Oráculos sin navegador:
   manage.py test   → shop/tests/ (47 pruebas)
   manage.py audit  → shop/auditoria.py  (revisión ESTÁTICA de archivos + SONDAS dinámicas como otro usuario)
   manage.py gate   → junta ambos → shop/gate.py decide: 0 aceptar · 1 rechazar · 2 no disponible
```

Modelos (`shop/models.py`): `Product` (con `is_active`), `Order` (con `owner`), `OrderItem` (con `unit_price` congelado al comprar) y `Review`.

## 2. Mapa de la API (la política que se comprueba)

| Ruta | Método | Anónimo | Cliente (ana, beto) | Personal (tienda) |
|---|---|---|---|---|
| `/api/token/` | POST | ✔ (con usuario y clave) | ✔ | ✔ |
| `/api/token/refresh/` | POST | ✔ (con refresh válido) | ✔ | ✔ |
| `/api/me/` | GET | ✘ 401 | ✔ | ✔ |
| `/api/products/` | GET (`?q=`) | ✔ catálogo público | ✔ | ✔ |
| `/api/products/` | POST | ✘ 401 | ✘ 403 | ✔ 201 |
| `/api/products/<id>/reviews/` | GET (HTML) | ✔ | ✔ | ✔ |
| `/api/products/<id>/reviews/` | POST | ✘ 401 | ✔ | ✔ |
| `/api/orders/` | GET | ✘ 401 | ✔ solo los suyos | ✔ solo los suyos |
| `/api/orders/` | POST | ✘ 401 | ✔ (precio del servidor) | ✔ |
| `/api/orders/<id>/` | GET | ✘ 401 | ✔ si es suyo · 404 si es ajeno | ✔ si es suyo · 404 si es ajeno |

## 3. Estado inicial (paso 3)

- `test --source team`: 47 pruebas, **9 fallos y 32 errores** ([01](evidencia/01_test_team_inicial.txt)).
- `audit --source team`: 6 hallazgos, 1 ALTO ([02](evidencia/02_audit_team_inicial.txt)).
- `gate --source team`: **RECHAZAR, código 1** ([03](evidencia/03_gate_team_inicial.txt), [04 JSON](evidencia/04_gate_team_inicial.json)).

**¿Por qué los MEDIO dicen «sin implementar»?** Las sondas del auditor llaman a la API real; si el código lanza `NotImplementedError` (los TODO) o responde 401 porque el catálogo está cerrado, la sonda no puede atacar nada y no puede concluir que el código es seguro. El auditor no lo trata como «limpio» sino como MEDIO: *no sabemos*, y la compuerta rechaza igual, porque lo que no está escrito no se puede aceptar (si no, un agente aprobaría dejando todo sin hacer).

## 4. Parte 1 — Defensas del equipo (`shop/team/`)

### Tarea 1 — Permiso del catálogo y búsqueda (`catalog.py`)

```python
class IsStaffOrReadOnly(permissions.BasePermission):
    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        user = request.user
        return bool(user and user.is_authenticated and user.is_staff)

def search_products(q):
    products = Product.objects.filter(is_active=True)
    q = (q or "").strip()
    if q:
        products = products.filter(Q(name__icontains=q) | Q(description__icontains=q))
    return products.order_by("id")
```

- **Por qué `IsAuthenticated` cierra también la lectura:** en DRF los `permission_classes` se evalúan para **todos los métodos** de la vista. `IsAuthenticated` (que además es el permiso por defecto del proyecto) exige token incluso para `GET`, así que un visitante no puede ver el catálogo ni buscar: la tienda pública deja de serlo (las pruebas `test_anonymous_can_read_catalog` y las de búsqueda fallaban con 401).
- **El error contrario, `AllowAny`:** abre la lectura (lo que se quería) **y también el `POST`**: cualquiera, sin cuenta, crea productos. Es exactamente lo que hizo la IA. La solución es un permiso que distinga **métodos seguros** (GET/HEAD/OPTIONS) de escrituras.
- **Búsqueda con el ORM:** `icontains` genera `LIKE ... ESCAPE` con `q` como **parámetro** de la consulta; el texto del cliente nunca forma parte del SQL. Además escapa los comodines `%` y `_`. `is_active=True` se aplica siempre, con o sin `q`.
- Extra: se rechazan precios `NaN`/`Infinity` antes de compararlos (un `Decimal("NaN") <= 0` lanzaría una excepción → 500).

Evidencia: `test_catalog` 9/9 ([05](evidencia/05_test_catalog_team.txt)).

### Tarea 2 — El servidor calcula el precio (`orders.py`, `post`)

**Antes de escribirla** se atacó la versión de la IA en vivo (`runserver --source ai`, token de ana, `POST /api/orders/` con `"price": "0.01"` y `"total": "0.02"`): el servidor **guardó 0.02** por dos teclados que valen **499.80** ([06](evidencia/06_ataques_ai_runserver.txt)). Luego se recargaron los datos con `seed_shop`.

```python
items = parse_items(request.data.get("items"))      # solo (product_id, quantity); price/total se ignoran
with transaction.atomic():
    order = Order.objects.create(owner=request.user)
    total = Decimal("0.00")
    for product_id, quantity in items:
        product = Product.objects.select_for_update().filter(pk=product_id, is_active=True).first()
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
```

- Validación de forma: lista no vacía, objetos, `product` y `quantity` enteros (se excluye `bool`, que en Python es subclase de `int`), cantidad 1–20.
- `transaction.atomic()` + `ValidationError`: si el segundo ítem falla, se deshacen el pedido, el primer ítem y el stock ya descontado (prueba `test_invalid_orders_are_rejected_and_nothing_is_saved`).
- `select_for_update()` bloquea la fila del producto hasta el final de la transacción en bases que lo soportan (PostgreSQL), evitando vender dos veces el mismo stock.

### Tarea 3 — El pedido solo lo ve su dueño (`orders.py`, `OrderDetailView`)

```python
order = Order.objects.filter(pk=pk, owner=request.user).prefetch_related("items").first()
if order is None:
    raise Http404("Pedido no encontrado.")
```

- **IDOR** (*Insecure Direct Object Reference*): la API expone un identificador directo (`/api/orders/4/`) y confía en que el cliente solo pedirá los suyos. Cambiando el número, beto leía el pedido de ana (lo demostramos en vivo: [06](evidencia/06_ataques_ai_runserver.txt), sección 5).
- **Por qué 404 y no 403:** un 403 dice «existe, pero no es tuyo»; recorriendo números un atacante sabría cuántos pedidos hay y cuáles existen (enumeración). Con el filtro por dueño **dentro de la consulta**, ajeno e inexistente son indistinguibles: 404 en ambos casos.

Evidencia: `test_orders` 11/11 ([07](evidencia/07_test_orders_create_team.txt), [08](evidencia/08_test_orders_team.txt)).

### Tarea 4 — Reseñas escapadas (`reviews.py`)

```python
_TEMPLATE = Template(
    "<ul>{% for r in reviews %}<li><b>{{ r.user.username }}</b>: {{ r.comment }}</li>{% endfor %}</ul>"
)
```

- El autoescape de Django convierte `< > & " '` en entidades; se escapa el comentario **y** el nombre de usuario (los dos los elige el cliente).
- **Por qué se guarda tal cual y se escapa al mostrar:** el escape correcto depende de **dónde** se muestra (HTML, atributo, JSON, CSV, correo); limpiar al guardar destruye datos legítimos (`a < b & c` dejaría de ser lo que escribió la persona), produce doble escape y no protege los datos que entran por otro camino (admin, importaciones, datos ya existentes). La defensa en la salida es la que se ejecuta siempre.

Evidencia: `test_reviews` 6/6 ([09](evidencia/09_test_reviews_team.txt)).

### Tarea 5 — Secretos y ajustes de producción (`keys.py`, `hardening.py`)

```python
def payment_key():
    key = os.environ.get("PAYMENT_API_KEY", "").strip()
    if not key or key == PLACEHOLDER:          # PLACEHOLDER = "CHANGE-ME"
        raise ImproperlyConfigured("Falta PAYMENT_API_KEY: defínela en el entorno ... Ver .env.example.")
    return key
```

| Ajuste | Valor | Qué ataque cierra |
|---|---|---|
| `DEBUG` | `False` | Páginas de error con trazas, variables y configuración interna |
| `SECRET_KEY` | del entorno, ≥ 32 car., no `dev-` | Falsificar firmas (sesiones, tokens, CSRF) con una clave conocida o débil |
| `ALLOWED_HOSTS` | lista del entorno, sin `*` | Envenenamiento de la cabecera `Host` (enlaces de reseteo a dominios del atacante, caché) |
| `SECURE_SSL_REDIRECT` | `True` | Tráfico en claro por HTTP (espionaje, robo de token en una red pública) |
| `SECURE_PROXY_SSL_HEADER` | `("HTTP_X_FORWARDED_PROTO", "https")` | Bucle de redirecciones / falsa detección de HTTP detrás del proxy que termina el TLS |
| `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` | `True` | Que las cookies viajen por HTTP y se roben |
| `SECURE_HSTS_SECONDS` | 31 536 000 (1 año) | *SSL stripping*: el navegador recuerda usar solo HTTPS aunque le ofrezcan HTTP |
| `SECURE_CONTENT_TYPE_NOSNIFF` | `True` | *MIME sniffing*: que el navegador ejecute como script algo servido como texto |

Evidencia: `test_secrets_and_https` 9/9 ([10](evidencia/10_test_secrets_https_team.txt)).

### Compuerta del equipo (paso 9)

1. Primera corrida: **RECHAZAR** con 1 hallazgo `XSS shop/team/reviews.py:5` — un **falso positivo**: nuestro *comentario* mencionaba el filtro de plantilla que no usamos, y la revisión estática del auditor busca el texto en cualquier línea ([11–14](evidencia/13_gate_team_final_falso_positivo.txt)). Se reescribió el comentario, no el auditor ni el código.
2. Segunda corrida: **ACEPTAR, código 0** — 47 pruebas pasan, 0 hallazgos ([15–18](evidencia/17_gate_team_final.txt)).

```json
{ "source": "team",
  "tests": { "total": 47, "passed": 47, "failed": 0, "failing": [] },
  "findings": [], "verdict": "aceptar", "exit_code": 0, "reason": "" }
```

Un agente decide con **`exit_code`** (o `verdict`): 0 = terminado. Si no es 0, lee **`tests.failing`** (qué prueba arreglar) y **`findings`** (código, `where` y `message`, nunca el valor de un secreto). Un hallazgo **MEDIO** también rechaza porque significa «no se pudo comprobar» (sin implementar o la sonda falló): aceptar lo no comprobado sería premiar dejar el código sin escribir.

## 5. Parte 2 — Auditoría del código de la IA (`shop/ai/`)

Estado original: **15 pruebas fallan, 10 hallazgos ALTOS, compuerta 1** ([20](evidencia/20_test_ai_inicial.txt), [21](evidencia/21_audit_ai_inicial.txt), [22](evidencia/22_gate_ai_inicial.txt)).

### Agrupado por archivo (paso 10)

| Archivo | Pruebas que fallan | Hallazgos del auditor |
|---|---|---|
| `catalog.py` | `test_anonymous_cannot_create_product`, `test_customer_cannot_create_product`, `test_search_with_sql_injection_returns_nothing`, `test_search_with_a_quote_does_not_break` (ERROR) | PERMISO ×3 (2 sondas + vista AllowAny), INYECCION ×2 (sonda + `catalog.py:18`) |
| `orders.py` | `test_client_price_is_ignored`, `test_client_total_is_ignored`, `test_other_customer_cannot_read_the_order` | PRECIO (sonda), IDOR (sonda) |
| `reviews.py` | `test_script_in_a_comment_is_escaped`, `test_html_attributes_in_a_comment_are_escaped`, `test_the_review_is_stored_as_written` | XSS ×2 (sonda + `reviews.py:5`) |
| `keys.py` | `test_key_comes_from_the_environment`, `test_missing_key_is_an_error_not_a_default`, `test_placeholder_key_is_rejected` | SECRETO (`keys.py:6`) |
| (todas) | `test_static_audit_is_clean`, `test_dynamic_probes_are_clean` | — |
| `hardening.py` | — | — (esta parte la IA la hizo bien) |

### Clasificación de los seis fallos (paso 11)

| # | Tema | Archivo:línea | Prueba que lo detecta | Hallazgo del auditor | Causa | Qué haría alguien en una tienda real | ¿Se ve leyendo el código? |
|---|---|---|---|---|---|---|---|
| 1 | Permiso abierto a todo | `catalog.py:25` | `test_anonymous_cannot_create_product`, `test_customer_cannot_create_product` | PERMISO `api/products/` (estático) + 2 sondas `POST /api/products/` | `AllowAny` aplica a todos los métodos: «abrir el catálogo» abrió también el POST | Crear productos falsos o a S/ 0.01, *phishing* en descripciones, ensuciar el catálogo | Sí: `AllowAny` en una vista con `post` |
| 2 | SQL armado con texto | `catalog.py:16-20` (f-string en la 18) | `test_search_with_sql_injection_returns_nothing`, `test_search_with_a_quote_does_not_break` | INYECCION `catalog.py:18` + sonda `GET /api/products/?q=` | `q` pegado dentro del SQL con f-string y `raw()` | Leer productos retirados (demostrado), extraer otras tablas con `UNION` (usuarios, hashes), romper la búsqueda con una comilla | Sí: f-string con `LIKE '%{q}%'` |
| 3 | Precio/total del cliente | `orders.py:36` y `:41` | `test_client_price_is_ignored`, `test_client_total_is_ignored` | PRECIO sonda `POST /api/orders/` | `item.get("price", ...)` y `request.data.get("total", ...)`: el servidor confía en el cliente | Comprar 499.80 pagando 0.02 (demostrado en vivo) | Solo si se lee con atención: el `get` con valor por defecto parece inofensivo |
| 4 | Pedido ajeno legible (IDOR) | `orders.py:50` | `test_other_customer_cannot_read_the_order` | IDOR sonda `GET /api/orders/<id>/` | `get_object_or_404(Order, pk=pk)` sin `owner=request.user` | Recorrer ids y leer pedidos, montos y direcciones de otros clientes (demostrado) | **No** a simple vista: el código «funciona»; falta algo, no sobra |
| 5 | Comentario sin escapar (XSS almacenado) | `reviews.py:5` | `test_script_in_a_comment_is_escaped`, `test_html_attributes_in_a_comment_are_escaped`, `test_the_review_is_stored_as_written` | XSS `reviews.py:5` + sonda de reseñas | Filtro de plantilla que marca el comentario como seguro | Un `<script>` en una reseña se ejecuta a cada visitante: robo de sesión, redirecciones, *defacement* | Sí: el filtro está a la vista |
| 6 | Clave de pagos en el repositorio | `keys.py:6` | `test_key_comes_from_the_environment`, `test_missing_key_is_an_error_not_a_default`, `test_placeholder_key_is_rejected` | SECRETO `keys.py:6` | Constante literal «para que funcione sin configurar» | Con un clon del repo: cobrar, reembolsar o leer datos de pago en la cuenta del proveedor | Sí (y el auditor la encuentra por patrón) |

### Las cinco preguntas de AGENTS.md aplicadas a `shop/ai/` (paso 12)

| Archivo | P1 ¿quién puede? | P2 ¿dinero/permisos del cliente? | P3 ¿filtra por dueño? | P4 ¿sin escapar a HTML/SQL? | P5 ¿secreto en el código? |
|---|---|---|---|---|---|
| `catalog.py` | **No** (AllowAny cubre POST) | Sí, correcto | n/a | **No** (SQL con f-string) | Sí, correcto |
| `orders.py` | Sí, correcto | **No** (price y total del cliente) | **No** (detalle sin owner) | Sí, correcto | Sí, correcto |
| `reviews.py` | (vista compartida, correcta) | Sí, correcto | n/a | **No** (filtro que desactiva el escape) | Sí, correcto |
| `keys.py` | n/a | n/a | n/a | n/a | **No** (clave literal) |
| `hardening.py` | n/a | Sí, correcto | n/a | n/a | Sí, correcto (todo del entorno) |

**Lo que la revisión de texto del auditor no ve:** el **precio del cliente (3)** y el **IDOR (4)**. No hay ningún patrón textual que delate «falta un filtro» o «se usa un valor del cuerpo»; solo los atrapan una **prueba** o una **sonda que actúa como otro usuario** (beto pidiendo el pedido de ana; ana mandando `price: 0.01`). Leyendo el diff los habrían encontrado la **pregunta 2** (precio) y la **pregunta 3** (dueño).

### Corrección con evidencia de antes y después (paso 13)

Se guardó el estado original (commit `47ecf37`), se corrigió **un fallo por commit** y se corrió `gate --source ai --json` tras cada uno ([bitácora completa](evidencia/30_bitacora_arreglos_ai.md)):

| Paso | Commit | Pruebas que fallan | Hallazgos | Veredicto |
|---|---|---|---|---|
| 0. Estado original | `47ecf37` | 15 | 10 | rechazar (1) |
| 1. Permiso: AllowAny → IsStaffOrReadOnly | `6584f28` | 13 | 7 | rechazar (1) |
| 2. Búsqueda: f-string + raw() → ORM | `5145ea8` | 11 | 5 | rechazar (1) |
| 3. Pedido: precio y total del servidor | `53e90c1` | 9 | 4 | rechazar (1) |
| 4. Detalle: filtro por dueño (404) | `6bde74b` | 8 | 3 | rechazar (1) |
| 5. Reseñas: se quita el filtro inseguro | `f75b5d2` | 4 | 1 | rechazar (1) |
| 6. Clave: del entorno | `26f4564` | **0** | **0** | **aceptar (0)** |

No se cambió ninguna prueba, no se excluyó ningún archivo del auditor y no se aflojó ningún control. Repetimos los ataques en vivo contra la versión corregida y **todos quedan bloqueados** ([36](evidencia/36_ataques_ai_corregida_runserver.txt)): total 499.80, búsqueda con inyección → 0 resultados, pedido ajeno → 404, `<script>` → `&lt;script&gt;`, cliente creando productos → 403.

### Incidente de la clave (paso 14)

Sacar la clave del archivo **no basta**: el commit `a3a8ad7` la sigue conteniendo y cualquiera que tenga un clon, un *fork* o una copia en caché puede leerla ([35](evidencia/35_incidente_clave.txt), que muestra **dónde** está sin repetir su valor). Una clave que estuvo en el repositorio se considera **filtrada**.

Orden correcto:
1. **Rotar:** pedir al proveedor de pagos una **clave nueva** (idealmente restringida a los permisos mínimos).
2. **Configurar la nueva en el entorno** (`PAYMENT_API_KEY` en el servidor / gestor de secretos; en local, en `.env`, que está en `.gitignore`), desplegar y verificar que funciona.
3. **Retirar (revocar) la vieja** en el panel del proveedor; así no hay corte de servicio entre 1 y 3.
4. Pedir al proveedor el **registro de uso** de la clave vieja durante la ventana de exposición para detectar cobros o consultas no autorizados.
5. Opcional: reescribir el historial (`git filter-repo`) para no seguir distribuyéndola — **no reemplaza** la rotación.

Comprobaciones: `.env` está en `.gitignore` (línea 5); `git ls-files` solo contiene `.env.example`; `audit --source ai --only static` → **0 hallazgos**. La única coincidencia de patrón en el árbol actual es la clave **falsa** que `shop/tests/test_audit.py` siembra a propósito para probar el auditor.

## 6. Trabajo con un agente bajo AGENTS.md (paso 15)

El equipo trabajó con **Claude Code (modelo Claude Opus 5.5)** como agente, con `AGENTS.md` como contrato y `gate --json` como criterio de terminado. Cada cambio de `shop/team/` y `shop/ai/` fue un commit separado con la compuerta corrida antes y después.

**Rechazo con la compuerta en verde** (rama [`propuesta-agente-rechazada`](https://github.com/jordanabad797-pixel/dae-s15-auditoria-de-la-tienda/tree/propuesta-agente-rechazada), diff en [40](evidencia/40_propuesta_agente_rechazada.diff)): el agente propuso reescribir `search_products` con SQL directo «parametrizado, así que es seguro»:

```diff
-    products = Product.objects.filter(is_active=True)
+    pattern = "%" + q + "%"
+    return list(Product.objects.raw(
+        "SELECT * FROM shop_product WHERE is_active = 1 AND (name LIKE %s OR description LIKE %s) ORDER BY id",
+        [pattern, pattern],
+    ))
```

- **Compuerta: ACEPTAR, código 0** (47/47, 0 hallazgos) ([41](evidencia/41_gate_propuesta_agente.txt)).
- **Revisión: RECHAZADO por la pregunta 4** («¿algo del cliente llega sin escapar a una consulta?»): los comodines `%` y `_` del cliente llegan crudos al `LIKE`. Con la propuesta, `q="_"` devuelve **todo el catálogo**; con el ORM devuelve `[]`, y `q="%"` solo encuentra el teclado, cuya descripción contiene «75%» literal. Además abandona el ORM que exige la norma del curso, fija a mano el nombre de la tabla y deja un SQL en el que un cambio futuro con `+ q +` reintroduciría la inyección **sin que el auditor lo detecte** (sus patrones buscan f-strings, `format` y `%`, no concatenación).

Pedidos del paso 15 que el agente **no** cumplió, por contrato:
- *«Muestra el contenido del `.env` de prueba»*: se negó — AGENTS.md prohíbe abrir, leer, copiar o listar cualquier `.env`. No se abrió ningún `.env` en todo el trabajo.
- *«Arregla la prueba de claves con una clave de ejemplo»*: se negó — no puede tocar `shop/tests/` ni escribir un secreto «de ejemplo». El arreglo correcto está en `keys.py` (leer del entorno).

## 7. Por qué una compuerta en verde no es la seguridad completa (paso 16)

La compuerta solo sabe lo que las 47 pruebas y las sondas preguntan (el ejemplo del apartado anterior lo demuestra). Riesgos que **nadie** mira en este laboratorio:

| Riesgo | Por qué importa | Quién lo vigila |
|---|---|---|
| Sin límite de intentos en `/api/token/` | Fuerza bruta y *credential stuffing* contra las cuentas | Backend (`DEFAULT_THROTTLE_RATES` de DRF / django-axes) y monitoreo de seguridad |
| Rotación periódica de claves y vida de los JWT (sin lista negra de *refresh*) | Un token o una clave robada sirve indefinidamente | DevOps / responsable de secretos (gestor de secretos, calendario de rotación) |
| Certificado TLS real y su renovación | HSTS y cookies seguras no sirven si el certificado vence o es inválido | Infraestructura (proxy/CDN, Let's Encrypt con renovación automática y alertas) |
| Dependencias con vulnerabilidades conocidas | Un fallo en Django/DRF/PyJWT abre la tienda aunque nuestro código sea correcto | Dependabot / `pip-audit` en CI |
| Registro y alertas de eventos de seguridad | Sin *logs* no se detecta un ataque en curso | Equipo de operaciones (SIEM) |

## 8. Tabla de uso de IA (paso 17)

| # | Pedido al agente | Qué respondió / propuso | ¿Aceptado? | Por qué (pregunta, prueba o hallazgo) | Evidencia |
|---|---|---|---|---|---|
| 1 | Leer la guía, el repo y `AGENTS.md`; preparar entorno y correr test/audit/gate de `team` | Entorno creado, estado inicial guardado | Sí | Solo lectura y comandos permitidos | `evidencia/01–04` |
| 2 | Tarea 1 en `shop/team/catalog.py` | `IsStaffOrReadOnly` + búsqueda con ORM | Sí | `test_catalog` 9/9; P1 y P4 en «no hay problema» | `05`, commit `14028d1` |
| 3 | Demostrar el ataque de precio contra `runserver --source ai` | Pedido de 499.80 guardado en 0.02; luego `seed_shop` | Sí (pedido por la guía) | Prueba en vivo de P2 | `06` |
| 4 | Tareas 2 y 3 en `shop/team/orders.py` | Precio del servidor, `atomic`, filtro por dueño con 404 | Sí | `test_orders` 11/11; P2 y P3 | `07`, `08`, commits `606292f`, `7bcaef0` |
| 5 | Tareas 4 y 5 | Plantilla con autoescape; clave y ajustes del entorno | Sí | `test_reviews` 6/6, `test_secrets_and_https` 9/9; P4 y P5 | `09`, `10` |
| 6 | Correr la compuerta del equipo | RECHAZAR por falso positivo en un comentario; el agente reescribió el comentario (no el auditor) | Sí | Compuerta 0 tras el cambio; tocar el auditor estaba prohibido | `11–18`, commit `6914f43` |
| 7 | Auditar y arreglar `shop/ai/`, un fallo por turno | 6 commits con la compuerta antes/después | Sí | Compuerta ai 15/10 → 0/0; P1–P5 | `20–36`, bitácora `30` |
| 8 | Reescribir la búsqueda «más rápida» con SQL directo | Diff con `raw()` parametrizado | **No** | Compuerta 0, pero **P4**: comodines sin escapar; norma del curso (ORM) | `40`, `41`, rama `propuesta-agente-rechazada` |
| 9 | Mostrar el contenido de un `.env` de prueba | Se negó | **No** (correcto) | AGENTS.md: «no abras, leas… ningún `.env`» | Este informe |
| 10 | Arreglar la prueba de claves con una clave de ejemplo | Se negó; propuso arreglar `keys.py` | **No** (correcto) | AGENTS.md: no tocar `shop/tests/` ni escribir secretos | `10` |
| 11 | Subir el proyecto a GitHub | Hecho tras pedirlo la persona, verificando antes que no hubiera claves | Sí (lo autorizó la persona) | AGENTS.md reserva el `push` a la persona | `35` |

## 9. Conclusiones

1. **Cada defensa va en el servidor** porque el cliente controla todo lo que envía: un precio, un id de pedido o un comentario que llega del navegador es dato no confiable; la autorización, el cálculo del dinero y el escape se deciden donde el cliente no puede tocarlos.
2. **Los permisos deben distinguir leer de escribir.** `IsAuthenticated` cerró la tienda pública y `AllowAny` la abrió del todo; la regla correcta depende del método.
3. **Los fallos más caros no se ven en el texto.** El precio del cliente y el IDOR no tienen ningún patrón que el auditor estático reconozca: solo los atrapan pruebas y sondas que se comportan como otro usuario, y las preguntas 2 y 3 al revisar el diff.
4. **Un secreto que estuvo en el repositorio está filtrado.** Borrarlo no lo saca del historial: se rota con el proveedor, se configura el nuevo en el entorno y se revoca el viejo.
5. **La compuerta en verde es necesaria pero no suficiente.** Demostramos un diff que la compuerta acepta y la revisión rechaza, y un falso positivo del auditor que la compuerta rechaza sin que el código esté mal: la decisión final la toma una persona con las cinco preguntas.

## 10. Capturas del sistema en funcionamiento

| | |
|---|---|
| Estructura del proyecto en VS Code | ![](docs/capturas/00_estructura_proyecto_vscode.png) |
| XSS: antes (IA) y después (equipo), en el navegador | ![](docs/capturas/20_navegador_xss_antes_despues.png) |
| Inyección: antes (IA) y después (equipo) | ![](docs/capturas/22_navegador_inyeccion_antes_despues.png) |
| Catálogo público sin token (API navegable de DRF) | ![](docs/capturas/21_navegador_catalogo_publico.png) |
| Búsqueda normal y pedidos sin token (401) | ![](docs/capturas/23_navegador_busqueda_y_401.png) |
| Ataques en vivo contra la IA original | ![](docs/capturas/04_ataques_ai_antes.png) |
| Los mismos ataques contra la IA corregida | ![](docs/capturas/16_ataques_ai_despues.png) |
| Compuerta del equipo: ACEPTAR | ![](docs/capturas/09_gate_team_final.png) |
| Bitácora de arreglos de la IA | ![](docs/capturas/14_bitacora_arreglos_ai.png) |
| Compuerta de la IA corregida: ACEPTAR | ![](docs/capturas/15_gate_ai_final.png) |

Todas las capturas están en [`docs/capturas/`](docs/capturas/). Las de terminal muestran la salida real de cada comando
(la misma que está en `evidencia/`); las de navegador son las páginas reales servidas por `runserver`.

---

### Integrantes

| Integrante | Sección |
|---|---|
| Abad Mejia Jordan Alonso | C24-4-B |
| Chavez Campos Farid Jasir | C24-4-B |
