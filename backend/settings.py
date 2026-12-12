import os

SECRET_KEY = os.environ['DJANGO_SECRET_KEY']
INSTALLED_APPS = ['django.contrib.auth', 'django.contrib.contenttypes', 'django.contrib.sessions', 'backend.shop']
TEMPLATES = [{
    'BACKEND': 'django.template.backends.django.DjangoTemplates',
    'DIRS': [],
    'APP_DIRS': True,
    'OPTIONS': {'context_processors': ['django.template.context_processors.request']},
}]
MIDDLEWARE = [
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
]
DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}}
ROOT_URLCONF = 'backend.urls'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
USE_TZ = True

ALLOWED_HOSTS = [h for h in os.environ.get('SHOP_ALLOWED_HOSTS', '').split(',') if h] or [
    'localhost', '127.0.0.1', 'testserver']
CSRF_TRUSTED_ORIGINS = [o for o in os.environ.get('SHOP_CSRF_ORIGINS', '').split(',') if o]

if os.environ.get('SHOP_POSTGRES_NAME'):
    DATABASES['default'] = {
        'ENGINE': 'django.db.backends.postgresql',
        'HOST': os.environ['SHOP_POSTGRES_HOST'],
        'PORT': os.environ.get('SHOP_POSTGRES_PORT', '5432'),
        'NAME': os.environ['SHOP_POSTGRES_NAME'],
        'USER': os.environ['SHOP_POSTGRES_USER'],
        'PASSWORD': os.environ['SHOP_POSTGRES_PASSWORD'],
    }

if os.environ.get('SHOP_TEST_POSTGRES_SOCKET'):
    DATABASES['default'] = {
        'ENGINE': 'django.db.backends.postgresql',
        'HOST': os.environ['SHOP_TEST_POSTGRES_SOCKET'],
        'PORT': os.environ.get('SHOP_TEST_POSTGRES_PORT', '55476'),
        'NAME': 'postgres',
        'TEST': {'NAME': 'test_commerce_foundation'},
    }
