from django.urls import path

from .shop.views import (csrf_token, login_view, logout_view, order_detail,
                         place_order, product_list, register)

urlpatterns = [
    path('api/products', product_list, name='product-list'),
    path('api/auth/csrf', csrf_token, name='csrf-token'),
    path('api/auth/register', register, name='register'),
    path('api/auth/login', login_view, name='login'),
    path('api/auth/logout', logout_view, name='logout'),
    path('api/orders', place_order, name='place-order'),
    path('api/orders/<int:order_id>', order_detail, name='order-detail'),
]
