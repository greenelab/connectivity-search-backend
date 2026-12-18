"""Connectivity search API settings."""
import os
from importlib.util import find_spec

import yaml

from .config import database_options, django_settings, flag, graph_uri

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
path = os.environ.get("CONNECTIVITY_CONFIG", os.path.join(BASE_DIR, "dj_hetmech", "secrets.yml"))
with open(path, encoding="utf-8") as read_file:
    secrets = yaml.safe_load(read_file)

DEBUG, SECRET_KEY, ALLOWED_HOSTS = django_settings(secrets, os.environ)
NEO4J_URI = graph_uri(secrets)
DEFAULT_AUTO_FIELD = "django.db.models.AutoField"
SECURE_REFERRER_POLICY = "no-referrer"
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT = not DEBUG
SECURE_HSTS_SECONDS = 0 if DEBUG else 3600
if flag(secrets, "BEHIND_HTTPS_PROXY"):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.postgres',
    'rest_framework',
    'django_filters',
    'corsheaders',
    'dj_hetmech_app',
]

if DEBUG and find_spec("django_extensions"):
    INSTALLED_APPS.append("django_extensions")

REST_FRAMEWORK = {
    # Public read-only API. Never process browser sessions or HTTP Basic credentials.
    'DEFAULT_AUTHENTICATION_CLASSES': (),
    'EXCEPTION_HANDLER': 'dj_hetmech_app.errors.api_exception_handler',
    'PAGE_SIZE': 25,
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.LimitOffsetPagination',
    'DEFAULT_FILTER_BACKENDS': ('django_filters.rest_framework.DjangoFilterBackend',),
}

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'dj_hetmech.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'dj_hetmech.wsgi.application'


# Database
# https://docs.djangoproject.com/en/2.1/ref/settings/#databases

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': secrets['db']['name'],
        'USER': secrets['db']['user'],
        'PASSWORD': secrets['db']['password'],
        'HOST': secrets['db']['host'],
        'PORT': secrets['db']['port'],
        'OPTIONS': database_options(secrets['db']),
    }
}


# Password validation
# https://docs.djangoproject.com/en/2.1/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/2.1/topics/i18n/

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/2.1/howto/static-files/
STATIC_ROOT = secrets.get("STATIC_ROOT", "/home/ubuntu/www/static/")
STATIC_URL = '/static/'

# The API serves public data to arbitrary downstream web clients.
CORS_ALLOW_ALL_ORIGINS = "CORS_ALLOWED_ORIGINS" not in secrets
CORS_ALLOWED_ORIGINS = secrets.get("CORS_ALLOWED_ORIGINS", [])
CORS_ALLOW_CREDENTIALS = False
CORS_URLS_REGEX = r"^/v1/"
CORS_ALLOW_METHODS = ("GET", "OPTIONS")
