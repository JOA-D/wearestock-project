import uuid
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, render, redirect
from django.contrib import messages
from catalog.models import Product, ProductVariant
from orders.models import Customer, Order, OrderItem
from .models import Store

def home(request):
    stores = Store.objects.filter(is_active=True)
    return render(request, "home.html", {"stores": stores})

def store_home(request, store_slug):
    store = get_object_or_404(Store, slug=store_slug, is_active=True)
    products = Product.objects.filter(store=store, is_active=True).select_related("category").prefetch_related("images", "variants")
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "")
    if query: products = products.filter(Q(name__icontains=query) | Q(description__icontains=query))
    if category: products = products.filter(category__slug=category)
    return render(request, "storefront/home.html", {"store": store, "products": products, "categories": store.categories.all(), "query": query})

def product_detail(request, store_slug, product_slug):
    store = get_object_or_404(Store, slug=store_slug, is_active=True)
    product = get_object_or_404(Product.objects.prefetch_related("images", "variants"), store=store, slug=product_slug, is_active=True)
    return render(request, "storefront/product.html", {"store": store, "product": product})

def checkout(request, store_slug):
    store = get_object_or_404(Store, slug=store_slug, is_active=True)
    if request.method != "POST": return redirect("storefront:home", store_slug=store.slug)
    product = get_object_or_404(Product, store=store, pk=request.POST.get("product_id"), is_active=True)
    variant_id = request.POST.get("variant_id")
    variant = get_object_or_404(ProductVariant, product=product, pk=variant_id, is_active=True) if variant_id else None
    try: quantity = int(request.POST.get("quantity", 1))
    except (TypeError, ValueError): quantity = 0
    if quantity < 1 or quantity > 20:
        messages.error(request, "Quantity must be between 1 and 20.")
        return redirect("storefront:product", store_slug=store.slug, product_slug=product.slug)
    if variant and variant.stock_quantity < quantity:
        messages.error(request, "Not enough stock for this option.")
        return redirect("storefront:product", store_slug=store.slug, product_slug=product.slug)
    name, phone, address = [request.POST.get(k, "").strip() for k in ("full_name", "phone", "address")]
    if not all([name, phone, address]):
        messages.error(request, "Name, phone and delivery address are required.")
        return redirect("storefront:product", store_slug=store.slug, product_slug=product.slug)
    with transaction.atomic():
        customer, created = Customer.objects.get_or_create(store=store, phone=phone, defaults={"full_name": name, "address": address, "email": request.POST.get("email", "")})
        if not created:
            customer.full_name, customer.address = name, address
            customer.email = request.POST.get("email", "")
            customer.save(update_fields=["full_name", "address", "email"])
        price = variant.effective_price if variant else product.base_price
        total = price * quantity
        order = Order.objects.create(store=store, customer=customer, order_number=uuid.uuid4().hex[:12].upper(), subtotal=total, total=total)
        OrderItem.objects.create(order=order, product=product, variant=variant, product_name=product.name, variant_label=" / ".join(filter(None, [variant.color, variant.size])) if variant else "", unit_price=price, quantity=quantity, line_total=total)
        if variant:
            variant.stock_quantity -= quantity
            variant.save(update_fields=["stock_quantity"])
    return redirect("storefront:order_success", store_slug=store.slug, order_number=order.order_number)

def order_success(request, store_slug, order_number):
    store = get_object_or_404(Store, slug=store_slug)
    order = get_object_or_404(Order, store=store, order_number=order_number)
    return render(request, "storefront/order_success.html", {"store": store, "order": order})
