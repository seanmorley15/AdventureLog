"""Settings for `manage.py test`.

Database credentials still come from the environment via `main.settings`.
Policy flags, cache, and background work are pinned so a developer `.env`
cannot change assertions or start geocode threads during the suite.
"""

from .settings import *  # noqa: F403

CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
    }
}

PHOTON_URL = ''
PHOTON_API_KEY = ''
TERMS_OF_SERVICE_URL = ''
PRIVACY_POLICY_URL = ''
DISABLE_REGISTRATION = False
ACCOUNT_EMAIL_VERIFICATION = 'none'
ACCOUNT_PASSWORD_MIN_LENGTH = 10
AUTH_PASSWORD_VALIDATORS_ENABLED = False
AUTH_PASSWORD_VALIDATORS = []

# Nearly every test creates users. The production hasher is slow on purpose (over 0.1 s a password),
# which made up more than half of the suite's running time.
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']

# Location.save starts a geocode thread that outlives the test transaction.
DISABLE_BACKGROUND_GEOCODE = True

# Production serves static files from a manifest that `collectstatic` writes; a test that renders a
# template (the admin, for one) has no such manifest.
STORAGES = {
    **STORAGES,  # noqa: F405
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}

# Background jobs are not run by a worker in tests. Tests queue them for real (into the test
# database) and run what is queued with `jobs.testing.run_pending_jobs`.
JOBS_RUN_INLINE = False

# Procrastinate logs a line for every job a test queues.
LOGGING = {**LOGGING, 'loggers': {**LOGGING['loggers'], 'procrastinate': {'level': 'WARNING'}}}  # noqa: F405

# The PDF export fetches map tiles from the network; tests draw plain maps instead. A test that wants
# tiles patches `adventures.services.exports.pdf.maps.fetch_tile` and turns this on.
PDF_MAP_TILES = False
