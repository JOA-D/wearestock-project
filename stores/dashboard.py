from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import get_object_or_404, render, redirect
from django.utils.text import slugify
from django import forms
from catalog.models import Product
from orders.models import Order
from .models import Store, Membership

class StoreForm(forms.ModelForm):
    class Meta:
        model = Store
        fields = ["name", "description", "contact_phone", "contact_email", "currency"]

class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ["category", "name", "description", "base_price", "compare_at_price", "is_active", "is_featured"]

def user_stores(user):
    return Store.objects.filter(memberships__user=user, is_active=True).distinct()

@login_required
def create_store(request):
    if request.method == "POST":
        form = StoreForm(request.POST)
        if form.is_valid():
            store = form.save(commit=False)
            base = slugify(store.name)
            slug, n = base, 2
            while Store.objects.filter(slug=slug).exists():
                slug, n = f"{base}-{n}", n + 1
            store.slug = slug
            store.save()
            Membership.objects.create(store=store, user=request.user, role=Membership.OWNER)
            return redirect("dashboard:home")
    else: form = StoreForm()
    return render(request, "dashboard/store_form.html", {"form": form})

@login_required
def home(request):
    store = user_stores(request.user).first()
    if not store: return redirect("dashboard:create_store")
    orders = Order.objects.filter(store=store)
    stats = {"products": store.products.count(), "orders": orders.count(), "revenue": orders.filter(status="delivered").aggregate(v=Sum("total"))["v"] or 0, "pending": orders.filter(status="pending").count()}
    return render(request, "dashboard/home.html", {"store": store, "stats": stats, "recent_orders": orders.select_related("customer")[:8]})

@login_required
def products(request):
    store = user_stores(request.user).first()
    if not store: return redirect("dashboard:create_store")
    return render(request, "dashboard/products.html", {"store": store, "products": store.products.select_related("category").all()})

@login_required
def product_create(request):
    store = user_stores(request.user).first()
    if not store: return redirect("dashboard:create_store")
    if request.method == "POST":
        form = ProductForm(request.POST)
        if form.is_valid():
            product = form.save(commit=False)
            product.store = store
            base = slugify(product.name)
            slug, n = base, 2
            while Product.objects.filter(store=store, slug=slug).exists():
                slug, n = f"{base}-{n}", n + 1
            product.slug = slug
            product.save()
            messages.success(request, "Product created.")
            return redirect("dashboard:products")
    else: form = ProductForm()
    form.fields["category"].queryset = store.categories.all()
    return render(request, "dashboard/product_form.html", {"form": form, "store": store})

@login_required
def orders(request):
    store = user_stores(request.user).first()
    if not store: return redirect("dashboard:create_store")
    return render(request, "dashboard/orders.html", {"store": store, "orders": store.orders.select_related("customer")[:100]})

@login_required
def order_status(request, order_id):
    store = user_stores(request.user).first()
    order = get_object_or_404(Order, store=store, pk=order_id)
    if request.method == "POST":
        status = request.POST.get("status")
        if status in dict(Order.STATUS_CHOICES):
            order.status = status
            order.save(update_fields=["status"])
            messages.success(request, "Order status updated.")
    return redirect("dashboard:orders")
