from django.urls import path
from . import dashboard

app_name = "dashboard"
urlpatterns = [
    path("", dashboard.home, name="home"),
    path("store/new/", dashboard.create_store, name="create_store"),
    path("store/<int:store_id>/switch/", dashboard.switch_store, name="switch_store"),
    path("settings/", dashboard.store_settings, name="settings"),
    path("products/", dashboard.products, name="products"),
    path("products/new/", dashboard.product_create, name="product_create"),
    path("products/<int:product_id>/edit/", dashboard.product_edit, name="product_edit"),
    path("products/<int:product_id>/archive/", dashboard.product_delete, name="product_delete"),
    path("products/<int:product_id>/images/<int:image_id>/delete/", dashboard.product_image_delete, name="product_image_delete"),
    path("products/<int:product_id>/variants/", dashboard.variants, name="variants"),
    path("products/<int:product_id>/variants/<int:variant_id>/edit/", dashboard.variant_edit, name="variant_edit"),
    path("products/<int:product_id>/variants/<int:variant_id>/delete/", dashboard.variant_delete, name="variant_delete"),
    path("categories/", dashboard.categories, name="categories"),
    path("categories/<int:category_id>/delete/", dashboard.category_delete, name="category_delete"),
    path("coupons/", dashboard.coupons, name="coupons"),
    path("coupons/<int:coupon_id>/delete/", dashboard.coupon_delete, name="coupon_delete"),
    path("customers/", dashboard.customers, name="customers"),
    path("reports/", dashboard.reports, name="reports"),
    path("orders/", dashboard.orders, name="orders"),
    path("orders/<int:order_id>/status/", dashboard.order_status, name="order_status"),
]
