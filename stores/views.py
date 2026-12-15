import uuid
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, render, redirect
from django.views.decorators.http import require_POST

from catalog.models import Product, ProductVariant
from orders.models import Coupon, Customer, Order, OrderItem
from .models import Store


CART_SESSION_KEY = "wearstock_carts"


def _cart_key(product_id, variant_id=None):
    return f"{product_id}:{variant_id or 0}"


def _get_cart(request, store):
    carts = request.session.get(CART_SESSION_KEY, {})
    return carts.get(str(store.pk), {})


def _save_cart(request, store, cart):
    carts = request.session.get(CART_SESSION_KEY, {})
    if cart:
        carts[str(store.pk)] = cart
    else:
        carts.pop(str(store.pk), None)
    request.session[CART_SESSION_KEY] = carts
    request.session.modified = True


def _cart_lines(store, cart):
    lines, subtotal = [], Decimal("0.00")
    for key, raw_quantity in cart.items():
        try:
            product_id, variant_id = key.split(":", 1)
            quantity = int(raw_quantity)
        except (ValueError, TypeError):
            continue
        if quantity < 1 or quantity > 20:
            continue
        product = Product.objects.filter(
            pk=product_id, store=store, is_active=True
        ).prefetch_related("images").first()
        if not product:
            continue
        variant = None
        if variant_id != "0":
            variant = ProductVariant.objects.filter(
                pk=variant_id, product=product, is_active=True
            ).first()
            if not variant:
                continue
        elif product.variants.exists():
            continue
        unit_price = variant.effective_price if variant else product.base_price
        line_total = unit_price * quantity
        lines.append({
            "key": key, "product": product, "variant": variant,
            "quantity": quantity, "unit_price": unit_price,
            "line_total": line_total,
        })
        subtotal += line_total
    return lines, subtotal


def home(request):
    stores = Store.objects.filter(is_active=True)
    return render(request, "home.html", {"stores": stores})


def store_home(request, store_slug):
    store = get_object_or_404(Store, slug=store_slug, is_active=True)
    products = Product.objects.filter(
        store=store,
        is_active=True,
    ).filter(
        Q(category__isnull=True) | Q(category__store=store)
    ).select_related("category").prefetch_related("images", "variants")

    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "")
    if query:
        products = products.filter(
            Q(name__icontains=query) | Q(description__icontains=query)
        )
    if category:
        products = products.filter(category__store=store, category__slug=category)

    return render(request, "storefront/home.html", {
        "store": store, "products": products,
        "categories": store.categories.all(), "query": query,
    })


def product_detail(request, store_slug, product_slug):
    store = get_object_or_404(Store, slug=store_slug, is_active=True)
    product = get_object_or_404(
        Product.objects.prefetch_related("images", "variants"),
        store=store, slug=product_slug, is_active=True,
    )
    return render(request, "storefront/product.html", {
        "store": store, "product": product,
    })


@require_POST
def cart_add(request, store_slug):
    store = get_object_or_404(Store, slug=store_slug, is_active=True)
    product = get_object_or_404(
        Product, pk=request.POST.get("product_id"), store=store, is_active=True
    )
    variant_id = request.POST.get("variant_id", "").strip()
    variant = None
    if product.variants.exists():
        if not variant_id:
            messages.error(request, "Choose a size or color option first.")
            return redirect("storefront:product", store_slug=store.slug, product_slug=product.slug)
        variant = get_object_or_404(
            ProductVariant, pk=variant_id, product=product, is_active=True
        )
    elif variant_id:
        messages.error(request, "This product has no selectable options.")
        return redirect("storefront:product", store_slug=store.slug, product_slug=product.slug)

    try:
        quantity = int(request.POST.get("quantity", 1))
    except (TypeError, ValueError):
        quantity = 0
    if quantity < 1 or quantity > 20:
        messages.error(request, "Choose a quantity between 1 and 20.")
        return redirect("storefront:product", store_slug=store.slug, product_slug=product.slug)
    if (variant and quantity > variant.stock_quantity) or (not variant and quantity > product.stock_quantity):
        messages.error(request, "The requested quantity is not available.")
        return redirect("storefront:product", store_slug=store.slug, product_slug=product.slug)

    cart = _get_cart(request, store)
    key = _cart_key(product.pk, variant.pk if variant else None)
    new_quantity = int(cart.get(key, 0)) + quantity
    if new_quantity > 20 or (variant and new_quantity > variant.stock_quantity) or (not variant and new_quantity > product.stock_quantity):
        messages.error(request, "The cart quantity exceeds available stock or the per-item limit.")
    else:
        cart[key] = new_quantity
        _save_cart(request, store, cart)
        messages.success(request, "Product added to your cart.")
    return redirect("storefront:cart", store_slug=store.slug)


def cart_view(request, store_slug):
    store = get_object_or_404(Store, slug=store_slug, is_active=True)
    cart = _get_cart(request, store)
    lines, subtotal = _cart_lines(store, cart)
    return render(request, "storefront/cart.html", {
        "store": store, "lines": lines, "subtotal": subtotal,
        "shipping_fee": store.shipping_fee, "total": subtotal + store.shipping_fee,
    })


@require_POST
def cart_update(request, store_slug):
    store = get_object_or_404(Store, slug=store_slug, is_active=True)
    cart = _get_cart(request, store)
    key = request.POST.get("key", "")
    if key not in cart:
        return redirect("storefront:cart", store_slug=store.slug)
    try:
        quantity = int(request.POST.get("quantity", 0))
    except (TypeError, ValueError):
        quantity = 0
    if quantity <= 0:
        cart.pop(key, None)
    elif quantity > 20:
        messages.error(request, "Maximum quantity is 20 per cart line.")
    else:
        lines, _ = _cart_lines(store, {key: cart[key]})
        if not lines:
            cart.pop(key, None)
        else:
            variant = lines[0]["variant"]
            if (variant and quantity > variant.stock_quantity) or (not variant and quantity > lines[0]["product"].stock_quantity):
                messages.error(request, "The requested quantity exceeds available stock.")
            else:
                cart[key] = quantity
    _save_cart(request, store, cart)
    return redirect("storefront:cart", store_slug=store.slug)


@require_POST
def cart_remove(request, store_slug):
    store = get_object_or_404(Store, slug=store_slug, is_active=True)
    cart = _get_cart(request, store)
    cart.pop(request.POST.get("key", ""), None)
    _save_cart(request, store, cart)
    return redirect("storefront:cart", store_slug=store.slug)


def checkout(request, store_slug):
    store = get_object_or_404(Store, slug=store_slug, is_active=True)
    cart = _get_cart(request, store)
    lines, subtotal = _cart_lines(store, cart)
    if not lines:
        messages.info(request, "Your cart is empty.")
        return redirect("storefront:cart", store_slug=store.slug)
    if request.method == "GET":
        return render(request, "storefront/checkout.html", {
            "store": store, "lines": lines, "subtotal": subtotal,
            "shipping_fee": store.shipping_fee,
            "total": subtotal + store.shipping_fee,
        })

    name = request.POST.get("full_name", "").strip()
    phone = request.POST.get("phone", "").strip()
    address = request.POST.get("address", "").strip()
    email = request.POST.get("email", "").strip()
    city = request.POST.get("city", "").strip()
    notes = request.POST.get("notes", "").strip()
    if not all([name, phone, address]):
        messages.error(request, "Name, phone and delivery address are required.")
        return redirect("storefront:checkout", store_slug=store.slug)

    with transaction.atomic():
        locked_lines = []
        current_subtotal = Decimal("0.00")
        for line in lines:
            product = Product.objects.select_for_update().filter(
                pk=line["product"].pk, store=store, is_active=True
            ).first()
            if not product:
                messages.error(request, "A product in your cart is no longer available.")
                return redirect("storefront:cart", store_slug=store.slug)
            variant = None
            if line["variant"]:
                variant = ProductVariant.objects.select_for_update().filter(
                    pk=line["variant"].pk, product=product, is_active=True
                ).first()
                if not variant or variant.stock_quantity < line["quantity"]:
                    messages.error(request, f"Not enough stock for {product.name}.")
                    return redirect("storefront:cart", store_slug=store.slug)
                price = variant.effective_price
            else:
                if product.variants.exists():
                    messages.error(request, f"Choose an option for {product.name}.")
                    return redirect("storefront:cart", store_slug=store.slug)
                if product.stock_quantity < line["quantity"]:
                    messages.error(request, f"Not enough stock for {product.name}.")
                    return redirect("storefront:cart", store_slug=store.slug)
                price = product.base_price
            amount = price * line["quantity"]
            current_subtotal += amount
            locked_lines.append((product, variant, line["quantity"], price, amount))

        coupon = None
        discount = Decimal("0.00")
        coupon_code = request.POST.get("coupon_code", "").strip().upper()
        if coupon_code:
            coupon = Coupon.objects.select_for_update().filter(
                store=store, code__iexact=coupon_code
            ).first()
            if not coupon or not coupon.is_valid():
                messages.error(request, "This discount code is invalid or expired.")
                return redirect("storefront:checkout", store_slug=store.slug)
            if coupon.discount_type == Coupon.PERCENTAGE:
                discount = current_subtotal * coupon.value / Decimal("100")
            else:
                discount = coupon.value
            discount = min(discount, current_subtotal).quantize(Decimal("0.01"))

        customer, created = Customer.objects.get_or_create(
            store=store, phone=phone,
            defaults={
                "user": request.user if request.user.is_authenticated else None,
                "full_name": name, "address": address, "email": email, "city": city,
            },
        )
        if not created:
            if customer.user_id and (
                not request.user.is_authenticated or customer.user_id != request.user.pk
            ):
                messages.error(
                    request,
                    "This phone number is linked to another customer account. Sign in to that account to continue.",
                )
                return redirect("storefront:checkout", store_slug=store.slug)
            customer.full_name, customer.address = name, address
            customer.email, customer.city = email, city
            customer.save()

        shipping = store.shipping_fee
        total = current_subtotal - discount + shipping
        order = Order.objects.create(
            store=store, customer=customer, coupon=coupon,
            order_number=uuid.uuid4().hex[:20].upper(),
            payment_method="cash_on_delivery",
            subtotal=current_subtotal, discount_amount=discount,
            shipping_fee=shipping, total=total, notes=notes,
        )
        for product, variant, quantity, price, amount in locked_lines:
            OrderItem.objects.create(
                order=order, product=product, variant=variant,
                product_name=product.name,
                variant_label=" / ".join(filter(None, [variant.color, variant.size])) if variant else "",
                unit_price=price, quantity=quantity, line_total=amount,
            )
            if variant:
                variant.stock_quantity -= quantity
                variant.save(update_fields=["stock_quantity"])
            else:
                product.stock_quantity -= quantity
                product.save(update_fields=["stock_quantity"])
        if coupon:
            coupon.uses += 1
            coupon.save(update_fields=["uses"])

    _save_cart(request, store, {})
    return redirect(
        "storefront:order_success",
        store_slug=store.slug, order_number=order.order_number,
    )


def order_success(request, store_slug, order_number):
    store = get_object_or_404(Store, slug=store_slug, is_active=True)
    order = get_object_or_404(
        Order.objects.prefetch_related("items"),
        store=store, order_number=order_number,
    )
    return render(request, "storefront/order_success.html", {
        "store": store, "order": order,
    })


@login_required
def customer_orders(request):
    from orders.models import Customer
    customer_ids = Customer.objects.filter(
        store__is_active=True, user=request.user
    ).values_list("id", flat=True)
    orders = Order.objects.filter(customer_id__in=customer_ids).select_related(
        "store", "customer"
    ).prefetch_related("items")
    return render(request, "accounts/orders.html", {"orders": orders})
