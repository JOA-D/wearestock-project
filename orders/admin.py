from django.contrib import admin
from .models import Coupon, Customer, Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product_name", "variant_label", "unit_price", "quantity", "line_total")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("order_number", "store", "customer", "status", "payment_method", "total", "created_at")
    list_filter = ("store", "status", "payment_method", "created_at")
    search_fields = ("order_number", "customer__full_name", "customer__phone")
    readonly_fields = ("order_number", "status", "subtotal", "discount_amount", "shipping_fee", "total", "created_at")
    inlines = [OrderItemInline]


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("full_name", "store", "phone", "email", "city", "created_at")
    list_filter = ("store", "created_at")
    search_fields = ("full_name", "phone", "email")


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ("code", "store", "discount_type", "value", "active", "uses", "max_uses")
    list_filter = ("store", "active", "discount_type")
    search_fields = ("code",)
