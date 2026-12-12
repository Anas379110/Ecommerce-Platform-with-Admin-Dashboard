from django.urls import path

from .shop.views import csrf_token, order_detail, place_order, product_list

urlpatterns = [
    path('api/products', product_list, name='product-list'),
    path('api/auth/csrf', csrf_token, name='csrf-token'),
    path('api/orders', place_order, name='place-order'),
    path('api/orders/<int:order_id>', order_detail, name='order-detail'),
]
