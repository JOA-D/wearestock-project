from django.urls import path
from . import views
app_name = "storefront"
urlpatterns = [
    path("", views.store_home, name="home"),
    path("product/<slug:product_slug>/", views.product_detail, name="product"),
    path("checkout/", views.checkout, name="checkout"),
    path("order/success/<str:order_number>/", views.order_success, name="order_success"),
]
