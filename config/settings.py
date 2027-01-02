import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Here rather than in manage.py, so WSGI and Celery get it too. Real env vars win over .env.
load_dotenv(BASE_DIR / '.env')


def _env_bool(name):
    return os.environ.get(name, '').strip().lower() in ('1', 'true', 'yes')


# Off unless asked for, so a deploy that forgets it is safe.
DEBUG = _env_bool('DEBUG')

SECRET_KEY = os.environ.get('SECRET_KEY', '')
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured('Set SECRET_KEY, or DEBUG=true for local development.')
    SECRET_KEY = 'insecure-local-development-only'

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')
    if host.strip()
]

# Only set this when a reverse proxy overwrites X-Forwarded-Proto and appends to
# X-Forwarded-For. Without one, clients could forge both headers.
BEHIND_PROXY = _env_bool('BEHIND_PROXY')
if BEHIND_PROXY:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 30 * 24 * 60 * 60

# The site is a public, read-only API: no users, sessions or admin.
INSTALLED_APPS = [
    'api.apps.PlayerstatsConfig',
    'rest_framework',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

WSGI_APPLICATION = 'config.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

APPEND_SLASH = False

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

REST_FRAMEWORK = {
    'DEFAULT_RENDERER_CLASSES': ['rest_framework.renderers.JSONRenderer'],
    'DEFAULT_AUTHENTICATION_CLASSES': [],
    'UNAUTHENTICATED_USER': None,  # the default needs django.contrib.auth
    # Counted in each process's memory, so approximate with several workers. The firm limit
    # on Gemini calls is in api/descriptions.py.
    'DEFAULT_THROTTLE_CLASSES': ['rest_framework.throttling.AnonRateThrottle'],
    'DEFAULT_THROTTLE_RATES': {'anon': '120/min', 'description': '20/min'},
    'NUM_PROXIES': 1 if BEHIND_PROXY else 0,
}

# Django's default only prints errors to the console when DEBUG is on.
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'root': {'handlers': ['console'], 'level': 'WARNING'},
}

# --- Celery ---------------------------------------------------------------
# The filesystem broker needs no extra service; messages are small files in
# BROKER_DIR. No result backend, so nothing accumulates over time.
BROKER_DIR = BASE_DIR / '.celery_broker'
(BROKER_DIR / 'control').mkdir(parents=True, exist_ok=True)

CELERY_BROKER_URL = 'filesystem://'
CELERY_BROKER_TRANSPORT_OPTIONS = {
    'data_folder_in': str(BROKER_DIR),
    'data_folder_out': str(BROKER_DIR),
    'control_folder': str(BROKER_DIR / 'control'),
}
CELERY_BEAT_SCHEDULE_FILENAME = str(BROKER_DIR / 'celerybeat-schedule')
CELERY_TIMEZONE = 'UTC'
CELERY_TASK_IGNORE_RESULT = True
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
