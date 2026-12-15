from django.urls import path
from . import dashboard
app_name = "dashboard"
urlpatterns = [
    path("", dashboard.home, name="home"),
    path("store/new/", dashboard.create_store, name="create_store"),
    path("products/", dashboard.products, name="products"),
    path("products/new/", dashboard.product_create, name="product_create"),
    path("orders/", dashboard.orders, name="orders"),
    path("orders/<int:order_id>/status/", dashboard.order_status, name="order_status"),
]
