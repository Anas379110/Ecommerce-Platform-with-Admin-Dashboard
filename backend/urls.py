from django.urls import path

from .shop.views import product_list

urlpatterns = [
    path('api/products', product_list, name='product-list'),
]
