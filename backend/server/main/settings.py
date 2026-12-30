"""
AdventureLog Server settings

Reference:
- Django settings: https://docs.djangoproject.com/en/stable/ref/settings/
"""

# Build paths inside the project like this: os.path.join(BASE_DIR, ...)
import os
from dotenv import load_dotenv
from os import getenv
from pathlib import Path
from urllib.parse import urlparse
from publicsuffix2 import get_sld

# ---------------------------------------------------------------------------
# Environment & Paths
# ---------------------------------------------------------------------------
# Load environment variables from .env file early so getenv works everywhere.
load_dotenv()

BASE_DIR = os.path.dirname(os.path.dirname(__file__))

# Quick-start development settings - unsuitable for production
# See Django deployment checklist for production hardening.

# ---------------------------------------------------------------------------
# Core Security & Debug
# ---------------------------------------------------------------------------
# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = getenv('SECRET_KEY')

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = getenv('DEBUG', 'false').lower() == 'true'

# ---------------------------------------------------------------------------
# Cloud Mode & Billing
# ---------------------------------------------------------------------------
CLOUD_MODE = getenv('CLOUD_MODE', 'false').lower() == 'true'
# Whether Immich, Wanderer and Endurain may live on a private/loopback address. Fine for a home
# server; on an instance strangers can sign up to, it lets any user reach the server's own
# network through an integration, so it is off in cloud mode unless set explicitly.
INTEGRATIONS_ALLOW_PRIVATE_NETWORKS = getenv(
    'INTEGRATIONS_ALLOW_PRIVATE_NETWORKS', 'false' if CLOUD_MODE else 'true'
).lower() == 'true'
CLOUD_TRIAL_DAYS = int(getenv('CLOUD_TRIAL_DAYS', '30'))
STRIPE_SECRET_KEY = getenv('STRIPE_SECRET_KEY', '')
STRIPE_WEBHOOK_SECRET = getenv('STRIPE_WEBHOOK_SECRET', '')
STRIPE_PRICE_ID = getenv('STRIPE_PRICE_ID', '')
STRIPE_PUBLISHABLE_KEY = getenv('STRIPE_PUBLISHABLE_KEY', '')

# ALLOWED_HOSTS = [
#     'localhost',
#     '127.0.0.1',
#     'server'
# ]
ALLOWED_HOSTS = ['*']  # In production, restrict to known hosts.

# ---------------------------------------------------------------------------
# Installed Apps
# ---------------------------------------------------------------------------
INSTALLED_APPS = (
    "allauth_ui",
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'storages',
    'django.contrib.sites',
    # Background jobs. Listed early so its app is ready before the apps that define tasks.
    'procrastinate.contrib.django',
    'rest_framework',
    'allauth',
    'allauth.account',
    'allauth.mfa',
    'allauth.headless',
    'allauth.socialaccount',
    'allauth.socialaccount.providers.github',
    'allauth.socialaccount.providers.openid_connect',
    'allauth.usersessions',
    'invitations',
    'drf_spectacular',
    'drf_spectacular_sidecar',
    'djmoney',
    'corsheaders',
    'adventures',
    'worldtravel',
    'jobs',
    'users',
    'billing.apps.BillingConfig',
    'cloud.apps.CloudConfig',
    'integrations',
    'django.contrib.gis',
    'widget_tweaks',
    'slippers',
    'django.contrib.humanize',

)

# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------
MIDDLEWARE = (
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'users.middleware.DisableCSRFForHeaderCredentialsMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'core.middleware.OverrideHostMiddleware',
    'core.middleware.ViewerTimezoneMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'users.middleware.EfficientSessionMiddleware',
    'cloud.middleware.CloudAccessMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'allauth.account.middleware.AccountMiddleware',
)

# ---------------------------------------------------------------------------
# Caching
# ---------------------------------------------------------------------------
def _build_caches():
    """
    The cache backend, chosen by CACHE_BACKEND.

    - memcached (default): the memcached bundled in the Docker image.
    - redis: an external Redis (REDIS_URL), for advanced deployments.
    - locmem / dummy: per-process memory, or no caching, for debugging.
    Unknown values fall back to memcached.
    """
    backend = getenv('CACHE_BACKEND', 'memcached').strip().lower()
    timeout = 60 * 60 * 24
    prefix = getenv('CACHE_KEY_PREFIX', '').strip()
    base = {'TIMEOUT': timeout, 'KEY_PREFIX': prefix}

    if backend == 'redis':
        return {
            'default': {
                **base,
                'BACKEND': 'django.core.cache.backends.redis.RedisCache',
                'LOCATION': getenv('REDIS_URL', 'redis://127.0.0.1:6379/0'),
            }
        }
    if backend == 'locmem':
        return {'default': {**base, 'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}
    if backend == 'dummy':
        return {'default': {**base, 'BACKEND': 'django.core.cache.backends.dummy.DummyCache'}}
    if backend != 'memcached':
        print(f"Unknown CACHE_BACKEND '{backend}', using memcached.")
    return {
        'default': {
            **base,
            'BACKEND': 'django.core.cache.backends.memcached.PyMemcacheCache',
            'LOCATION': getenv('MEMCACHED_LOCATION', '127.0.0.1:11211'),
            'OPTIONS': {
                # A memcached outage is a cache miss, not a 500.
                'ignore_exc': True,
                'no_delay': True,
                'use_pooling': True,
            },
        }
    }


CACHES = _build_caches()

# Sessions read from the cache first and fall back to the database, which stays the
# source of truth. The cached copy is short-lived (see main/sessions.py).
SESSION_ENGINE = 'main.sessions'
SESSION_CACHE_SECONDS = int(getenv('SESSION_CACHE_SECONDS', '300'))

# For backwards compatibility for Django 1.8
MIDDLEWARE_CLASSES = MIDDLEWARE

ROOT_URLCONF = 'main.urls'

# WSGI_APPLICATION = 'demo.wsgi.application'

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
# Using legacy PG environment variables for compatibility with existing setups

def env(*keys, default=None):
    """Return the first non-empty environment variable from a list of keys."""
    for key in keys:
        value = os.getenv(key)
        if value:
            return value
    return default

DATABASES = {
    'default': {
        'ENGINE': 'django.contrib.gis.db.backends.postgis',
        'NAME': env('PGDATABASE', 'POSTGRES_DB'),
        'USER': env('PGUSER', 'POSTGRES_USER'),
        'PASSWORD': env('PGPASSWORD', 'POSTGRES_PASSWORD'),
        'HOST': env('PGHOST', default='localhost'),
        'PORT': int(env('PGPORT', default='5432')),
        # Reuse DB connections across requests (seconds). 0 = close every request.
        'CONN_MAX_AGE': int(getenv('PG_CONN_MAX_AGE', '300')),
        'CONN_HEALTH_CHECKS': True,
        'OPTIONS': {
            'sslmode': 'prefer',  # Prefer SSL, but allow non-SSL connections
        },
    }
}

# runserver starts a new thread per request. Persistent connections are
# thread-local, so CONN_MAX_AGE cannot reuse them and leaks until Postgres
# hits max_connections. Close after each request in DEBUG unless overridden.
if DEBUG and 'PG_CONN_MAX_AGE' not in os.environ:
    DATABASES['default']['CONN_MAX_AGE'] = 0

# Internationalization
# https://docs.djangoproject.com/en/1.7/topics/i18n/

# ---------------------------------------------------------------------------
# Internationalization
# ---------------------------------------------------------------------------
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_L10N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Site URL (optional convenience for reverse-proxy / single-domain setups)
# ---------------------------------------------------------------------------
SITE_URL = getenv('SITE_URL', '').strip().rstrip('/')


def _env_explicit(name: str) -> bool:
    return name in os.environ


# ---------------------------------------------------------------------------
# Frontend URL & Cookies
# ---------------------------------------------------------------------------
# Derive frontend URL from environment and configure cookie behavior.
unParsedFrontenedUrl = getenv('FRONTEND_URL') or (SITE_URL if SITE_URL else 'http://localhost:3000')
FRONTEND_URL = unParsedFrontenedUrl.translate(str.maketrans('', '', '\'"'))

SESSION_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_NAME = 'sessionid'

# Secure cookies if frontend is served over HTTPS
SESSION_COOKIE_SECURE = FRONTEND_URL.startswith('https')
CSRF_COOKIE_SECURE = FRONTEND_URL.startswith('https')

# Dynamically determine cookie domain to support subdomains while avoiding IPs
hostname = urlparse(FRONTEND_URL).hostname
is_ip_address = hostname.replace('.', '').isdigit()
is_single_label = '.' not in hostname  # single-label hostnames (e.g., "localhost")

if is_ip_address or is_single_label:
    SESSION_COOKIE_DOMAIN = None
    CSRF_COOKIE_DOMAIN = None
else:
    cookie_domain = get_sld(hostname)
    SESSION_COOKIE_DOMAIN = f".{cookie_domain}" if cookie_domain else hostname
    CSRF_COOKIE_DOMAIN = SESSION_COOKIE_DOMAIN


# ---------------------------------------------------------------------------
# Static & Media Files
# ---------------------------------------------------------------------------
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_ROOT = BASE_DIR / "staticfiles"
STATIC_URL = '/static/'

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'  # Must match NGINX root for media serving
STATICFILES_DIRS = [BASE_DIR / 'static']

MEDIA_STORAGE_LIMIT_BYTES = int(getenv('MEDIA_STORAGE_LIMIT_BYTES', '0') or 0)
MEDIA_STORAGE_LIMIT_MB = int(getenv('MEDIA_STORAGE_LIMIT_MB', '0') or 0)
if MEDIA_STORAGE_LIMIT_BYTES <= 0 and MEDIA_STORAGE_LIMIT_MB > 0:
    MEDIA_STORAGE_LIMIT_BYTES = MEDIA_STORAGE_LIMIT_MB * 1024 * 1024

# The largest unpacked JSON and single file a backup or collection import may contain. A tiny zip
# can unpack to gigabytes, which would take the server down.
BACKUP_DATA_MAX_MB = int(getenv('BACKUP_DATA_MAX_MB', '50'))
BACKUP_FILE_MAX_MB = int(getenv('BACKUP_FILE_MAX_MB', '100'))

MEDIA_STORAGE = getenv('MEDIA_STORAGE', 'local').lower()
USE_S3_MEDIA = MEDIA_STORAGE == 's3'

STORAGES = {
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    }
}

if USE_S3_MEDIA:
    STORAGES["default"] = {
        "BACKEND": "storages.backends.s3boto3.S3Boto3Storage",
    }
    AWS_ACCESS_KEY_ID = getenv('AWS_ACCESS_KEY_ID')
    AWS_SECRET_ACCESS_KEY = getenv('AWS_SECRET_ACCESS_KEY')
    AWS_STORAGE_BUCKET_NAME = getenv('AWS_STORAGE_BUCKET_NAME')
    AWS_S3_ENDPOINT_URL = getenv('AWS_S3_ENDPOINT_URL') or None
    AWS_S3_REGION_NAME = getenv('AWS_S3_REGION_NAME') or None
    AWS_S3_ADDRESSING_STYLE = getenv('AWS_S3_ADDRESSING_STYLE', 'path')
    AWS_S3_SIGNATURE_VERSION = getenv('AWS_S3_SIGNATURE_VERSION', 's3v4')
    AWS_S3_CUSTOM_DOMAIN = getenv('AWS_S3_CUSTOM_DOMAIN') or None
    AWS_QUERYSTRING_AUTH = getenv('AWS_QUERYSTRING_AUTH', 'true').lower() == 'true'
    AWS_QUERYSTRING_EXPIRE = int(getenv('AWS_QUERYSTRING_EXPIRE', '3600'))
    AWS_S3_FILE_OVERWRITE = getenv('AWS_S3_FILE_OVERWRITE', 'true').lower() == 'true'
    AWS_DEFAULT_ACL = None

SILENCED_SYSTEM_CHECKS = ["slippers.E001"]

# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [os.path.join(BASE_DIR, 'templates'), ],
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

ALLAUTH_UI_THEME = "dim"

# ---------------------------------------------------------------------------
# Authentication & Accounts
# ---------------------------------------------------------------------------
DISABLE_REGISTRATION = getenv('DISABLE_REGISTRATION', 'false').lower() == 'true'
# Whether people who are not signed in can see anything: public and unlisted collections, public
# places and profiles, and guest links. False makes the server signed-in only: public things are
# shown to signed-in users alone and nothing new can be made public (#1124).
ALLOW_PUBLIC_ACCESS = getenv('ALLOW_PUBLIC_ACCESS', 'true').lower() == 'true'
DISABLE_REGISTRATION_MESSAGE = getenv('DISABLE_REGISTRATION_MESSAGE', 'Registration is disabled. Please contact the administrator if you need an account.')
TERMS_OF_SERVICE_URL = getenv('TERMS_OF_SERVICE_URL', '').strip()
PRIVACY_POLICY_URL = getenv('PRIVACY_POLICY_URL', '').strip()

SOCIALACCOUNT_ALLOW_SIGNUP = getenv('SOCIALACCOUNT_ALLOW_SIGNUP', 'false').lower() == 'true'

AUTH_USER_MODEL = 'users.CustomUser'
ACCOUNT_ADAPTER = 'users.adapters.CustomAccountAdapter'
INVITATIONS_ADAPTER = ACCOUNT_ADAPTER
INVITATIONS_ACCEPT_INVITE_AFTER_SIGNUP = True
INVITATIONS_EMAIL_SUBJECT_PREFIX = 'AdventureLog: '
SOCIALACCOUNT_ADAPTER = 'users.adapters.CustomSocialAccountAdapter'
ACCOUNT_SIGNUP_FORM_CLASS = 'users.invitations.forms.CustomSignupForm'

# Avoid a django_session write on every request. EfficientSessionMiddleware
# extends expiry at most once per SESSION_TOUCH_INTERVAL_SECONDS instead.
SESSION_SAVE_EVERY_REQUEST = False
SESSION_COOKIE_AGE = int(getenv('SESSION_COOKIE_AGE', str(60 * 60 * 24 * 14)))  # 2 weeks
SESSION_TOUCH_INTERVAL_SECONDS = int(getenv('SESSION_TOUCH_INTERVAL_SECONDS', str(60 * 60 * 24)))

# Track sessions at login (and once via EfficientSessionMiddleware). Do not enable
# USERSESSIONS_TRACK_ACTIVITY — that writes on every request.
USERSESSIONS_TRACK_ACTIVITY = False

LOGIN_REDIRECT_URL = FRONTEND_URL  # Redirect to frontend after login

SOCIALACCOUNT_LOGIN_ON_GET = True
INVITATIONS_INVITE_FORM = 'users.invitations.forms.UseAdminInviteForm'
INVITATIONS_SIGNUP_REDIRECT_URL = f"{FRONTEND_URL}/signup"
INVITATIONS_SIGNUP_REDIRECT = f"{FRONTEND_URL}/signup"
INVITATIONS_CONFIRMATION_URL_NAME = 'accept-invite'

HEADLESS_FRONTEND_URLS = {
    "account_confirm_email": f"{FRONTEND_URL}/user/verify-email/{{key}}",
    "account_reset_password": f"{FRONTEND_URL}/user/reset-password",
    "account_reset_password_from_key": f"{FRONTEND_URL}/user/reset-password/{{key}}",
    "account_signup": f"{FRONTEND_URL}/signup",
    # Fallback if handshake with provider fails and `next` URL is lost.
    "socialaccount_login_error": f"{FRONTEND_URL}/account/provider/callback",
}

AUTHENTICATION_BACKENDS = [
    'users.backends.NoPasswordAuthBackend',
    # 'allauth.account.auth_backends.AuthenticationBackend',
    # 'django.contrib.auth.backends.ModelBackend',
]

EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
SITE_ID = 1
ACCOUNT_EMAIL_REQUIRED = True
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_AUTHENTICATION_METHOD = 'username_email'
# none: never verify | optional: send link, allow login | mandatory: block login until verified
_ACCOUNT_EMAIL_VERIFICATION = getenv('ACCOUNT_EMAIL_VERIFICATION', 'none').strip().lower()
ACCOUNT_EMAIL_VERIFICATION = (
    _ACCOUNT_EMAIL_VERIFICATION
    if _ACCOUNT_EMAIL_VERIFICATION in ('none', 'optional', 'mandatory')
    else 'none'
)

SOCIALACCOUNT_EMAIL_AUTHENTICATION = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = (
    getenv('SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT', 'false').lower() == 'true'
)
SOCIALACCOUNT_AUTO_SIGNUP = True  # Allow auto-signup post adapter checks

# Enable or disable app-level rate limiting/throttling globally.
# Defaults to disabled for local/dev convenience.
ENABLE_RATE_LIMITS = getenv('ENABLE_RATE_LIMITS', 'false').lower() == 'true'

# Centralized API rate limit defaults (override via env vars as needed).
RATE_LIMIT_RATES = {
    'user': getenv('RATE_LIMIT_USER', '10000/hour'),
    'image_proxy': getenv('RATE_LIMIT_IMAGE_PROXY', '60/minute'),
    # A results list loads many photos at once, so this is higher than the other proxies.
    'place_photo': getenv('RATE_LIMIT_PLACE_PHOTO', '300/minute'),
    'image_import': getenv('RATE_LIMIT_IMAGE_IMPORT', '12/minute'),
    'external_geocode': getenv('RATE_LIMIT_EXTERNAL_GEOCODE', '120/minute'),
    'external_recommendations': getenv('RATE_LIMIT_EXTERNAL_RECOMMENDATIONS', '30/minute'),
    'external_wikipedia': getenv('RATE_LIMIT_EXTERNAL_WIKIPEDIA', '60/minute'),
    'external_sunrise_sunset': getenv('RATE_LIMIT_EXTERNAL_SUNRISE_SUNSET', '30/minute'),
    # GET /api/account/deletion-preview/ and privacy-preview/ (see AccountPreviewThrottle).
    'account_preview': getenv('RATE_LIMIT_ACCOUNT_PREVIEW', '30/minute'),
    # The GET …-preview/ endpoints of collections and locations (see SharingPreviewThrottle).
    'sharing_preview': getenv('RATE_LIMIT_SHARING_PREVIEW', '60/minute'),
    # POST /api/collections/{id}/add-travelers/ (see AddTravelersThrottle).
    'add_travelers': getenv('RATE_LIMIT_ADD_TRAVELERS', '30/minute'),
    # POST /api/notifications/{id}/leave-visits/ (see LeaveVisitsThrottle).
    'leave_visits': getenv('RATE_LIMIT_LEAVE_VISITS', '30/minute'),
    # Always applied on Endurain connect (see EndurainAuthThrottle).
    'endurain_auth': getenv('RATE_LIMIT_ENDURAIN_AUTH', '10/minute'),
    # Always applied on the mobile app's sign-in code exchange (see MobileAuthThrottle).
    'mobile_auth': getenv('RATE_LIMIT_MOBILE_AUTH', '20/minute'),
}

SUNRISE_SUNSET_CACHE_TIMEOUT = int(getenv('SUNRISE_SUNSET_CACHE_TIMEOUT', str(60 * 60 * 24 * 30)))
WIKIPEDIA_DESC_CACHE_TIMEOUT = int(getenv('WIKIPEDIA_DESC_CACHE_TIMEOUT', str(60 * 60 * 24 * 7)))
WIKIPEDIA_SUMMARY_CACHE_TIMEOUT = int(getenv('WIKIPEDIA_SUMMARY_CACHE_TIMEOUT', str(60 * 60 * 24 * 7)))
EXTERNAL_API_CACHE_TIMEOUT = int(getenv('EXTERNAL_API_CACHE_TIMEOUT', str(60 * 60 * 24)))
# Seconds OpenStreetMap lookups (Nominatim, Photon, Overpass) are cached. Google results are never
# cached: its terms allow caching only place IDs and coordinates.
OSM_CACHE_TIMEOUT = int(getenv('OSM_CACHE_TIMEOUT', str(60 * 60 * 24)))

NOMINATIM_BASE_URL = getenv('NOMINATIM_BASE_URL', '').strip()
OVERPASS_URL = getenv('OVERPASS_URL', '').strip()
PHOTON_URL = getenv('PHOTON_URL', '').strip()
PHOTON_API_KEY = getenv('PHOTON_API_KEY', '').strip()

# Map tiles drawn into exported PDFs (trip books and field guides). The server fetches them while it
# makes the file; if they cannot be fetched the maps are drawn without a basemap. Set
# PDF_MAP_TILES=false to never contact the tile server. The URL takes {z}, {x} and {y}; an "@2x"
# in it is read as retina tiles. The default is the OpenStreetMap tile server, whose usage policy
# (https://operations.osmfoundation.org/policies/tiles/) is for light use; point this at your own
# or a paid tile server if you export many large trips.
PDF_MAP_TILES = getenv('PDF_MAP_TILES', 'true').lower() == 'true'
PDF_MAP_TILE_URL = getenv('PDF_MAP_TILE_URL', 'https://tile.openstreetmap.org/{z}/{x}/{y}.png')
PDF_MAP_ATTRIBUTION = getenv('PDF_MAP_ATTRIBUTION', '© OpenStreetMap contributors')

# The small map on an item without a photo. The server draws it once per spot, in the background, and
# keeps it. MAP_PICTURES=false never contacts a map server for it. The source is the address of a map
# style or a TileJSON file (OpenMapTiles or Protomaps layout); only the server uses it, so it may hold a key.
MAP_PICTURES = getenv('MAP_PICTURES', 'true').lower() == 'true'
MAP_PICTURE_SOURCE_URL = getenv('MAP_PICTURE_SOURCE_URL', '').strip() or 'https://tiles.openfreemap.org/planet'

FORCE_SOCIALACCOUNT_LOGIN = getenv('FORCE_SOCIALACCOUNT_LOGIN', 'false').lower() == 'true' # When true, only social login is allowed (no password login) and the login page will show only social providers or redirect directly to the first provider if only one is configured.

# Minimum password length enforced by allauth when AUTH_PASSWORD_VALIDATORS is empty.
ACCOUNT_PASSWORD_MIN_LENGTH = int(getenv('ACCOUNT_PASSWORD_MIN_LENGTH', '10'))

# When enabled, Django's built-in password validators are applied (similarity, common
# passwords, numeric-only, and minimum length via MinimumLengthValidator).
AUTH_PASSWORD_VALIDATORS_ENABLED = getenv('AUTH_PASSWORD_VALIDATORS_ENABLED', 'false').lower() == 'true'

if AUTH_PASSWORD_VALIDATORS_ENABLED:
    AUTH_PASSWORD_VALIDATORS = [
        {
            'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
        },
        {
            'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
            'OPTIONS': {
                'min_length': ACCOUNT_PASSWORD_MIN_LENGTH,
            },
        },
        {
            'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
        },
        {
            'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
        },
    ]
else:
    AUTH_PASSWORD_VALIDATORS = []

if getenv('EMAIL_BACKEND', 'console') == 'console':
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
else:
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
    EMAIL_HOST = getenv('EMAIL_HOST')
    EMAIL_USE_TLS = getenv('EMAIL_USE_TLS', 'true').lower() == 'true'
    EMAIL_PORT = getenv('EMAIL_PORT', 587)
    EMAIL_USE_SSL = getenv('EMAIL_USE_SSL', 'false').lower() == 'true'
    EMAIL_HOST_USER = getenv('EMAIL_HOST_USER')
    EMAIL_HOST_PASSWORD = getenv('EMAIL_HOST_PASSWORD')
    DEFAULT_FROM_EMAIL = getenv('DEFAULT_FROM_EMAIL')

# True only when real SMTP is set up. Optional mail (comment mentions) checks this flag
# rather than EMAIL_HOST, which Django defaults to 'localhost'.
SMTP_CONFIGURED = EMAIL_BACKEND.endswith('smtp.EmailBackend') and bool(getenv('EMAIL_HOST'))

# EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
# EMAIL_HOST = 'smtp.resend.com'
# EMAIL_USE_TLS = False
# EMAIL_PORT = 2465
# EMAIL_USE_SSL = True
# EMAIL_HOST_USER = 'resend'
# EMAIL_HOST_PASSWORD = ''
# DEFAULT_FROM_EMAIL = 'mail@mail.user.com'

# ---------------------------------------------------------------------------
# Account Rate Limits
# ---------------------------------------------------------------------------
# Configure rate limits for allauth authentication actions to prevent abuse
# Format: "action": "count/period/scope"
# Examples: "5/m/user" = 5 per minute per user, "20/m/ip" = 20 per minute per IP
ACCOUNT_RATE_LIMITS = {
    "change_password": "5/m/user",           # 5 password changes per minute per user
    "change_phone": "1/m/user",              # 1 phone change per minute per user
    "manage_email": "10/m/user",             # 10 email management actions per minute per user
    "reset_password": "20/m/ip,5/m/key",     # 20 per minute per IP, 5 per minute per email
    "reauthenticate": "10/m/user",           # 10 reauthentication attempts per minute per user
    "reset_password_from_key": "20/m/ip",    # 20 password resets per minute per IP
    "signup": "20/m/ip",                     # 20 signups per minute per IP (prevents mass registration)
    "login": "30/m/ip",                      # 30 login attempts per minute per IP
    "login_failed": "10/m/ip,5/5m/key",      # 10 failed logins per minute per IP, 5 per 5 min per user
    "confirm_email": "1/3m/key",             # 1 email confirmation per 3 minutes per email
} if ENABLE_RATE_LIMITS else {}

# ---------------------------------------------------------------------------
# Django REST Framework
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'users.authentication.APIKeyAuthentication',
        'users.authentication.SessionTokenAuthentication',
        'rest_framework.authentication.SessionAuthentication',
    ),
    # Endpoints are closed unless a view opens them with an explicit permission class.
    'DEFAULT_PERMISSION_CLASSES': ('rest_framework.permissions.IsAuthenticated',),
    'EXCEPTION_HANDLER': 'core.exceptions.api_exception_handler',
    'DEFAULT_SCHEMA_CLASS': 'core.openapi.AutoSchema',
    # DRF 3.18 reports many=True validation errors as a dict keyed by index; keep the list format.
    'LIST_SERIALIZER_ERRORS_AS_DICT': False,
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.UserRateThrottle',
    ] if ENABLE_RATE_LIMITS else [],
    'DEFAULT_THROTTLE_RATES': RATE_LIMIT_RATES if ENABLE_RATE_LIMITS else {
        # Endurain auth throttle is always-on and needs its rate registered.
        'endurain_auth': RATE_LIMIT_RATES['endurain_auth'],
        'mobile_auth': RATE_LIMIT_RATES['mobile_auth'],
    },
}

# ---------------------------------------------------------------------------
# API documentation (drf-spectacular). See API.md.
# ---------------------------------------------------------------------------
from main import openapi as _openapi  # noqa: E402

SPECTACULAR_SETTINGS = {
    'TITLE': _openapi.TITLE,
    'DESCRIPTION': _openapi.DESCRIPTION,
    'VERSION': _openapi.VERSION,
    'TAGS': _openapi.TAGS,
    'SCHEMA_PATH_PREFIX': r'/api/',
    'SERVE_INCLUDE_SCHEMA': False,
    'SERVE_PUBLIC': True,
    'SERVE_PERMISSIONS': ['rest_framework.permissions.AllowAny'],
    # Separate request and response components, so read-only and write-only fields are exact.
    'COMPONENT_SPLIT_REQUEST': True,
    'SWAGGER_UI_DIST': 'SIDECAR',
    'SWAGGER_UI_FAVICON_HREF': 'SIDECAR',
    'REDOC_DIST': 'SIDECAR',
    'SWAGGER_UI_SETTINGS': {
        'deepLinking': True,
        'persistAuthorization': True,
        'filter': True,
        'displayOperationId': False,
    },
    'POSTPROCESSING_HOOKS': [
        'drf_spectacular.hooks.postprocess_schema_enums',
        'core.openapi.merge_fragments',
    ],
    # Choice sets used by several fields get one shared name instead of a generated one.
    'ENUM_NAME_OVERRIDES': {
        'TimezoneEnum': 'core.timezones.TIMEZONES',
        # A location's price and a visit's cost choose from the same currencies.
        'PriceCurrencyEnum': 'djmoney.settings.CURRENCY_CHOICES',
        'LodgingTypeEnum': 'adventures.models.choices.LODGING_TYPES',
        'CollectionRoleEnum': 'adventures.models.collection.CollectionMember.Role',
        'CollectionVisibilityEnum': 'adventures.models.collection.Collection.Visibility',
        'CollectionTypeEnum': 'adventures.models.collection.Collection.Type',
        'TripStatusEnum': ['upcoming', 'in_progress', 'completed'],
        'ImageSourceEnum': 'adventures.models.media.ContentImage.Source',
        'ItineraryContentTypeEnum': ['location', 'lodging', 'transportation', 'note', 'checklist'],
        'PlaceableContentTypeEnum': ['location', 'lodging', 'transportation', 'note', 'checklist', 'visit'],
        'NotificationKindEnum': 'adventures.models.notification.Notification.Kind',
        'VisitSourceEnum': 'worldtravel.models.VisitSource',
        'MarkStopResultEnum': ['marked', 'skipped', 'failed'],
        'ImageContentTypeEnum': [
            'location', 'transportation', 'note', 'lodging', 'visit', 'collectionitineraryday', 'activity', 'trail',
        ],
    },
}

# Hand-written OpenAPI paths for routes that are not DRF views (django-allauth headless).
OPENAPI_FRAGMENTS = [str(BASE_DIR / 'openapi' / 'allauth.yaml')]

if DEBUG:
    REST_FRAMEWORK['DEFAULT_RENDERER_CLASSES'] = (
        'rest_framework.renderers.JSONRenderer',
        'rest_framework.renderers.BrowsableAPIRenderer',
    )
else:
    REST_FRAMEWORK['DEFAULT_RENDERER_CLASSES'] = (
        'rest_framework.renderers.JSONRenderer',
    )


# ---------------------------------------------------------------------------
# CORS & CSRF
# ---------------------------------------------------------------------------
if _env_explicit('CSRF_TRUSTED_ORIGINS'):
    _csrf_origins_raw = getenv('CSRF_TRUSTED_ORIGINS', 'http://localhost')
elif SITE_URL:
    _csrf_origins_raw = SITE_URL
else:
    _csrf_origins_raw = 'http://localhost'

CORS_ALLOWED_ORIGINS = [origin.strip() for origin in _csrf_origins_raw.split(',') if origin.strip()]
CSRF_TRUSTED_ORIGINS = CORS_ALLOWED_ORIGINS
CORS_ALLOW_CREDENTIALS = True

DEFAULT_AUTO_FIELD = 'django.db.models.AutoField'

# ---------------------------------------------------------------------------
# Background jobs (Procrastinate: a queue stored in Postgres, run by a worker process)
# ---------------------------------------------------------------------------
# The worker is `manage.py procrastinate worker`. The container starts it under supervisord
# (WORKER_ENABLED=false turns that off when a separate worker container is used).
# The worker imports the `tasks.py` of every installed app. See "Background jobs" in API.md.
WORKER_CONCURRENCY = int(getenv('WORKER_CONCURRENCY', '3'))
# Run user-facing jobs (exports, imports) inside the request instead of queueing them.
# For a development server without a worker; the API answers the same way.
JOBS_RUN_INLINE = getenv('JOBS_RUN_INLINE', 'false').lower() == 'true'
# How long a finished export stays downloadable before it is deleted.
JOB_RESULT_TTL_HOURS = int(getenv('JOB_RESULT_TTL_HOURS', '24'))
# Worker settings: a worker that stops sending heartbeats for this long lost its jobs.
PROCRASTINATE_WORKER_DEFAULTS = {
    'update_heartbeat_interval': 10,
    'stalled_worker_timeout': 60,
}

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'INFO',
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}

# ---------------------------------------------------------------------------
# Public URLs & Third-Party Integrations
# ---------------------------------------------------------------------------
PUBLIC_URL = getenv('PUBLIC_URL') or (SITE_URL if SITE_URL else 'http://localhost:8000')

# Major release version of AdventureLog, not including the patch version date.
# Mobile app sign-in through the server's browser providers (see users/services/mobile_auth.py).
# The app's redirect URIs are matched exactly. The default is the official app's.
MOBILE_AUTH_REDIRECT_URIS = [
    uri.strip() for uri in getenv('MOBILE_AUTH_REDIRECT_URIS', 'adventurelog://auth/callback').split(',') if uri.strip()
]
MOBILE_AUTH_HANDOFF_SECONDS = 10 * 60  # how long the browser has to finish signing in
MOBILE_AUTH_CODE_SECONDS = 60  # how long the app has to redeem the code

ADVENTURELOG_RELEASE_VERSION = 'v0.14.1'
# Wikimedia limits clients that give no contact address. The project's own, never the operator's or a user's.
EXTERNAL_USER_AGENT = f'AdventureLog/{ADVENTURELOG_RELEASE_VERSION} (https://adventurelog.app)'

# https://github.com/dr5hn/countries-states-cities-database/tags
COUNTRY_REGION_JSON_VERSION = 'v5.2.0'

# External service keys (do not hardcode secrets)
GOOGLE_MAPS_API_KEY = '' if CLOUD_MODE else getenv('GOOGLE_MAPS_API_KEY', '')
STRAVA_CLIENT_ID = getenv('STRAVA_CLIENT_ID', '')
STRAVA_CLIENT_SECRET = getenv('STRAVA_CLIENT_SECRET', '')
