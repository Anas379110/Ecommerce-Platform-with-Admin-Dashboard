import os

SECRET_KEY = os.environ['DJANGO_SECRET_KEY']
INSTALLED_APPS = ['backend.shop']
DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}}
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
USE_TZ = True
