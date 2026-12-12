from django.urls import path

from .shop.views import (catalog_page, csrf_token, login_page, login_submit, login_view,
                         logout_submit, logout_view, og_image, order_detail, order_page,
                         place_order, place_order_page, product_list, register,
                         register_page, register_submit)

urlpatterns = [
    path('', catalog_page, name='catalog-page'),
    path('og.png', og_image, name='og-image'),
    path('accounts/login', login_page, name='login-page'),
    path('accounts/login/submit', login_submit, name='login-submit'),
    path('accounts/register', register_page, name='register-page'),
    path('accounts/register/submit', register_submit, name='register-submit'),
    path('accounts/logout', logout_submit, name='logout-submit'),
    path('orders', place_order_page, name='place-order-page'),
    path('orders/<int:order_id>', order_page, name='order-page'),
    path('api/products', product_list, name='product-list'),
    path('api/auth/csrf', csrf_token, name='csrf-token'),
    path('api/auth/register', register, name='register'),
    path('api/auth/login', login_view, name='login'),
    path('api/auth/logout', logout_view, name='logout'),
    path('api/orders', place_order, name='place-order'),
    path('api/orders/<int:order_id>', order_detail, name='order-detail'),
]
