from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Sum, Count, F
from django.shortcuts import get_object_or_404, render, redirect
from django.utils.text import slugify

from catalog.models import Category, Product, ProductImage, ProductVariant
from orders.models import Coupon, Customer, Order, OrderItem
from .models import Store, Membership


class StoreForm(forms.ModelForm):
    class Meta:
        model = Store
        fields = ["name", "description", "contact_phone", "contact_email", "currency", "shipping_fee", "address", "logo"]

    def clean_shipping_fee(self):
        value = self.cleaned_data["shipping_fee"]
        if value < 0:
            raise forms.ValidationError("Shipping fee cannot be negative.")
        return value


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ["category", "name", "description", "base_price", "stock_quantity", "compare_at_price", "is_active", "is_featured"]

    def clean(self):
        cleaned = super().clean()
        price, compare = cleaned.get("base_price"), cleaned.get("compare_at_price")
        if price is not None and price <= 0:
            self.add_error("base_price", "Price must be greater than zero.")
        if price is not None and compare is not None and compare <= price:
            self.add_error("compare_at_price", "Compare-at price must exceed the selling price.")
        return cleaned


def _attach_product_images(request, product):
    image_field = forms.ImageField()
    uploads = request.FILES.getlist("images")
    if len(uploads) > 10:
        messages.error(request, "Upload no more than 10 images at a time.")
    for upload in uploads[:10]:
        if upload.size > 5 * 1024 * 1024:
            messages.error(request, f"{upload.name} exceeds the 5 MB image limit.")
            continue
        try:
            image_field.clean(upload)
        except forms.ValidationError:
            messages.error(request, f"{upload.name} is not a valid image.")
            continue
        ProductImage.objects.create(product=product, image=upload, alt_text=product.name, is_primary=not product.images.exists())


def user_stores(user):
    return Store.objects.filter(memberships__user=user, is_active=True).distinct()


def current_store(user, request=None):
    stores = user_stores(user)
    selected_id = request.session.get("active_store_id") if request else None
    if selected_id:
        selected = stores.filter(pk=selected_id).first()
        if selected:
            return selected
    return stores.first()


def has_store_role(user, store, roles):
    return Membership.objects.filter(user=user, store=store, role__in=roles).exists()


@login_required
def create_store(request):
    if request.method == "POST":
        form = StoreForm(request.POST, request.FILES)
        if form.is_valid():
            store = form.save(commit=False)
            base = slugify(store.name) or "store"
            slug, number = base, 2
            while Store.objects.filter(slug=slug).exists():
                slug, number = f"{base}-{number}", number + 1
            store.slug = slug
            store.save()
            Membership.objects.create(store=store, user=request.user, role=Membership.OWNER)
            request.session["active_store_id"] = store.pk
            messages.success(request, "Your store has been created.")
            return redirect("dashboard:home")
    else:
        form = StoreForm()
    return render(request, "dashboard/store_form.html", {"form": form})


@login_required
def home(request):
    store = current_store(request.user, request)
    if not store:
        return redirect("dashboard:create_store")
    orders = Order.objects.filter(store=store)
    stats = {
        "products": store.products.filter(is_active=True).count(),
        "orders": orders.count(),
        "revenue": orders.filter(status=Order.DELIVERED).aggregate(value=Sum("total"))["value"] or 0,
        "pending": orders.filter(status=Order.PENDING).count(),
    }
    return render(request, "dashboard/home.html", {"store": store, "stats": stats, "recent_orders": orders.select_related("customer")[:8]})


@login_required
def products(request):
    store = current_store(request.user, request)
    if not store:
        return redirect("dashboard:create_store")
    return render(request, "dashboard/products.html", {
        "store": store,
        "products": store.products.select_related("category").all(),
        "can_manage": has_store_role(request.user, store, [Membership.OWNER, Membership.MANAGER]),
    })


@login_required
def product_create(request):
    store = current_store(request.user, request)
    if not store:
        return redirect("dashboard:create_store")
    if not has_store_role(request.user, store, [Membership.OWNER, Membership.MANAGER]):
        messages.error(request, "You do not have permission to manage products.")
        return redirect("dashboard:products")
    if request.method == "POST":
        form = ProductForm(request.POST, request.FILES)
        form.fields["category"].queryset = store.categories.all()
        if form.is_valid():
            product = form.save(commit=False)
            product.store = store
            base = slugify(product.name) or "product"
            slug, number = base, 2
            while Product.objects.filter(store=store, slug=slug).exists():
                slug, number = f"{base}-{number}", number + 1
            product.slug = slug
            product.save()
            _attach_product_images(request, product)
            messages.success(request, "Product created.")
            return redirect("dashboard:products")
    else:
        form = ProductForm()
        form.fields["category"].queryset = store.categories.all()
    return render(request, "dashboard/product_form.html", {"form": form, "store": store})


@login_required
def product_delete(request, product_id):
    store = current_store(request.user, request)
    if not store:
        return redirect("dashboard:create_store")
    if request.method != "POST":
        return redirect("dashboard:products")
    if not has_store_role(request.user, store, [Membership.OWNER, Membership.MANAGER]):
        messages.error(request, "You do not have permission to archive products.")
        return redirect("dashboard:products")
    product = get_object_or_404(Product, pk=product_id, store=store)
    product.is_active = not product.is_active
    product.save(update_fields=["is_active"])
    if product.is_active:
        messages.success(request, "Product restored and visible in your storefront.")
    else:
        messages.success(request, "Product archived. Existing order history and stock records were preserved.")
    return redirect("dashboard:products")


@login_required
def orders(request):
    store = current_store(request.user, request)
    if not store:
        return redirect("dashboard:create_store")
    return render(request, "dashboard/orders.html", {
        "store": store, "orders": store.orders.select_related("customer")[:100],
        "can_manage": has_store_role(request.user, store, [Membership.OWNER, Membership.MANAGER]),
    })


@login_required
def order_status(request, order_id):
    store = current_store(request.user, request)
    if not store:
        return redirect("dashboard:create_store")
    if request.method != "POST":
        return redirect("dashboard:orders")
    if not has_store_role(request.user, store, [Membership.OWNER, Membership.MANAGER]):
        messages.error(request, "You do not have permission to update orders.")
        return redirect("dashboard:orders")
    order = get_object_or_404(Order.objects.prefetch_related("items"), store=store, pk=order_id)
    status = request.POST.get("status")
    if status not in dict(Order.STATUS_CHOICES):
        messages.error(request, "Invalid order status.")
    elif order.status == Order.CANCELLED and status != Order.CANCELLED:
        messages.error(request, "A cancelled order cannot be reopened.")
    elif status == Order.CANCELLED and order.status != Order.CANCELLED:
        with transaction.atomic():
            locked_order = Order.objects.select_for_update().get(pk=order.pk, store=store)
            if locked_order.status != Order.CANCELLED:
                for item in locked_order.items.select_related("variant").all():
                    if item.variant_id:
                        ProductVariant.objects.filter(pk=item.variant_id).update(stock_quantity=F("stock_quantity") + item.quantity)
                    elif not item.variant_label:
                        Product.objects.filter(pk=item.product_id).update(stock_quantity=F("stock_quantity") + item.quantity)
                locked_order.status = Order.CANCELLED
                locked_order.save(update_fields=["status"])
        messages.success(request, "Order cancelled and available stock restored.")
    else:
        order.status = status
        order.save(update_fields=["status"])
        messages.success(request, "Order status updated.")
    return redirect("dashboard:orders")


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "parent"]


class VariantForm(forms.ModelForm):
    sku = forms.CharField(max_length=80, required=True)

    class Meta:
        model = ProductVariant
        fields = ["sku", "color", "size", "price", "stock_quantity", "is_active"]

    def clean_price(self):
        value = self.cleaned_data.get("price")
        if value is not None and value <= 0:
            raise forms.ValidationError("Variant price must be greater than zero.")
        return value


class CouponForm(forms.ModelForm):
    class Meta:
        model = Coupon
        fields = ["code", "discount_type", "value", "active", "starts_at", "ends_at", "max_uses"]

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()

    def clean(self):
        cleaned = super().clean()
        value, discount_type = cleaned.get("value"), cleaned.get("discount_type")
        if value is not None and value <= 0:
            self.add_error("value", "Discount must be greater than zero.")
        if discount_type == Coupon.PERCENTAGE and value is not None and value > 100:
            self.add_error("value", "Percentage discounts cannot exceed 100%.")
        starts_at, ends_at = cleaned.get("starts_at"), cleaned.get("ends_at")
        if starts_at and ends_at and ends_at <= starts_at:
            self.add_error("ends_at", "End date must be after the start date.")
        return cleaned


def _manager_store(request):
    store = current_store(request.user, request)
    if store and has_store_role(request.user, store, [Membership.OWNER, Membership.MANAGER]):
        return store
    return None


@login_required
def product_edit(request, product_id):
    store = _manager_store(request)
    if not store:
        messages.error(request, "You do not have permission to manage products.")
        return redirect("dashboard:home")
    product = get_object_or_404(Product, store=store, pk=product_id)
    if request.method == "POST":
        form = ProductForm(request.POST, request.FILES, instance=product)
        form.fields["category"].queryset = store.categories.all()
        if form.is_valid():
            form.save()
            _attach_product_images(request, product)
            messages.success(request, "Product updated.")
            return redirect("dashboard:products")
    else:
        form = ProductForm(instance=product)
        form.fields["category"].queryset = store.categories.all()
    return render(request, "dashboard/product_form.html", {"form": form, "store": store, "product": product})


@login_required
def product_image_delete(request, product_id, image_id):
    store = _manager_store(request)
    if not store or request.method != "POST":
        return redirect("dashboard:products")
    image = get_object_or_404(ProductImage, pk=image_id, product__pk=product_id, product__store=store)
    image.image.delete(save=False)
    image.delete()
    messages.success(request, "Product image deleted.")
    return redirect("dashboard:product_edit", product_id=product_id)


@login_required
def variants(request, product_id):
    store = _manager_store(request)
    if not store:
        messages.error(request, "You do not have permission to manage inventory.")
        return redirect("dashboard:home")
    product = get_object_or_404(Product, pk=product_id, store=store)
    if request.method == "POST":
        form = VariantForm(request.POST)
        if form.is_valid():
            variant = form.save(commit=False)
            variant.product = product
            variant.save()
            messages.success(request, "Product option and stock saved.")
            return redirect("dashboard:variants", product_id=product.pk)
    else:
        form = VariantForm()
    return render(request, "dashboard/variants.html", {"store": store, "product": product, "form": form, "variants": product.variants.all()})


@login_required
def variant_delete(request, product_id, variant_id):
    store = _manager_store(request)
    if not store or request.method != "POST":
        return redirect("dashboard:products")
    variant = get_object_or_404(ProductVariant, pk=variant_id, product__pk=product_id, product__store=store)
    variant.delete()
    messages.success(request, "Product option deleted.")
    return redirect("dashboard:variants", product_id=product_id)


@login_required
def categories(request):
    store = _manager_store(request)
    if not store:
        messages.error(request, "You do not have permission to manage categories.")
        return redirect("dashboard:home")
    if request.method == "POST":
        form = CategoryForm(request.POST)
        form.fields["parent"].queryset = store.categories.all()
        if form.is_valid():
            category = form.save(commit=False)
            category.store = store
            base = slugify(category.name) or "category"
            slug, number = base, 2
            while Category.objects.filter(store=store, slug=slug).exclude(pk=category.pk).exists():
                slug, number = f"{base}-{number}", number + 1
            category.slug = slug
            category.save()
            messages.success(request, "Category saved.")
            return redirect("dashboard:categories")
    else:
        form = CategoryForm()
        form.fields["parent"].queryset = store.categories.all()
    return render(request, "dashboard/categories.html", {"store": store, "categories": store.categories.all(), "form": form})


@login_required
def category_delete(request, category_id):
    store = _manager_store(request)
    if not store or request.method != "POST":
        return redirect("dashboard:categories")
    category = get_object_or_404(Category, pk=category_id, store=store)
    category.delete()
    messages.success(request, "Category deleted. Products remain available without a category.")
    return redirect("dashboard:categories")


@login_required
def store_settings(request):
    store = _manager_store(request)
    if not store:
        messages.error(request, "Only store owners and managers can change settings.")
        return redirect("dashboard:home")
    if request.method == "POST":
        form = StoreForm(request.POST, request.FILES, instance=store)
        if form.is_valid():
            form.save()
            messages.success(request, "Store settings updated.")
            return redirect("dashboard:settings")
    else:
        form = StoreForm(instance=store)
    return render(request, "dashboard/store_form.html", {"form": form, "store": store, "editing": True})


@login_required
def coupons(request):
    store = _manager_store(request)
    if not store:
        messages.error(request, "You do not have permission to manage discounts.")
        return redirect("dashboard:home")
    if request.method == "POST":
        form = CouponForm(request.POST)
        if form.is_valid():
            coupon = form.save(commit=False)
            coupon.store = store
            coupon.code = coupon.code.strip().upper()
            coupon.save()
            messages.success(request, "Discount code saved.")
            return redirect("dashboard:coupons")
    else:
        form = CouponForm()
    return render(request, "dashboard/coupons.html", {"store": store, "coupons": store.coupons.all(), "form": form})


@login_required
def coupon_delete(request, coupon_id):
    store = _manager_store(request)
    if not store or request.method != "POST":
        return redirect("dashboard:coupons")
    coupon = get_object_or_404(Coupon, pk=coupon_id, store=store)
    coupon.delete()
    messages.success(request, "Discount code deleted.")
    return redirect("dashboard:coupons")


@login_required
def customers(request):
    store = current_store(request.user, request)
    if not store:
        return redirect("dashboard:create_store")
    return render(request, "dashboard/customers.html", {"store": store, "customers": store.customers.annotate(order_count=Count("orders")).order_by("-created_at")})


@login_required
def reports(request):
    store = current_store(request.user, request)
    if not store:
        return redirect("dashboard:create_store")
    orders = store.orders.all()
    summary = {
        "orders": orders.count(), "pending": orders.filter(status=Order.PENDING).count(),
        "delivered": orders.filter(status=Order.DELIVERED).count(), "cancelled": orders.filter(status=Order.CANCELLED).count(),
        "revenue": orders.filter(status=Order.DELIVERED).aggregate(total=Sum("total"))["total"] or 0,
        "products": store.products.count(), "customers": store.customers.count(),
    }
    best_sellers = OrderItem.objects.filter(order__store=store, order__status=Order.DELIVERED).values("product_name").annotate(quantity_sold=Sum("quantity"), revenue=Sum("line_total")).order_by("-quantity_sold")[:10]
    return render(request, "dashboard/reports.html", {"store": store, "summary": summary, "best_sellers": best_sellers})


@login_required
def switch_store(request, store_id):
    if request.method != "POST":
        return redirect("dashboard:home")
    store = get_object_or_404(user_stores(request.user), pk=store_id, is_active=True)
    request.session["active_store_id"] = store.pk
    return redirect("dashboard:home")


@login_required
def variant_edit(request, product_id, variant_id):
    store = _manager_store(request)
    if not store:
        messages.error(request, "You do not have permission to manage inventory.")
        return redirect("dashboard:home")
    product = get_object_or_404(Product, pk=product_id, store=store)
    variant = get_object_or_404(ProductVariant, pk=variant_id, product=product)
    if request.method == "POST":
        form = VariantForm(request.POST, instance=variant)
        if form.is_valid():
            form.save()
            messages.success(request, "Product option and stock updated.")
            return redirect("dashboard:variants", product_id=product.pk)
    else:
        form = VariantForm(instance=variant)
    return render(request, "dashboard/variant_form.html", {"store": store, "product": product, "form": form, "variant": variant})
