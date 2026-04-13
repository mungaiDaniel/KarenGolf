

import os
from datetime import timedelta

# ─────────────────────────────────────────────────────────────────────────────
#  Local development database URL
#  Change 'your_password' and 'golf_db' to match your local PostgreSQL setup
# ─────────────────────────────────────────────────────────────────────────────
postgre_local_base = "postgresql://postgres:username@localhost/golf_db"



class Config:
    """
    Base config — shared settings inherited by all environments.
    Never instantiate this directly.
    """
    # ── Security ──────────────────────────────────────────────────
    SECRET_KEY                   = os.environ.get('SECRET_KEY') or 'kcc-dev-secret-change-in-production'

    # ── SQLAlchemy ────────────────────────────────────────────────
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ECHO                = False        # set True to log SQL queries

    # ── JWT ───────────────────────────────────────────────────────
    JWT_SECRET_KEY                  = os.environ.get('JWT_SECRET_KEY') or 'kcc-jwt-secret-change-in-production'
    JWT_ACCESS_TOKEN_EXPIRES        = timedelta(days=1)
    JWT_REFRESH_TOKEN_EXPIRES       = timedelta(days=30)
    JWT_TOKEN_LOCATION              = ['headers']
    JWT_HEADER_NAME                 = 'Authorization'
    JWT_HEADER_TYPE                 = 'Bearer'
    JWT_BLACKLIST_ENABLED           = True
    JWT_BLACKLIST_TOKEN_CHECKS      = ['access', 'refresh']

    # ── CORS ──────────────────────────────────────────────────────
    # During development allow all origins.
    # Lock this down to your React Native / web domain in production.
    CORS_ORIGINS                    = os.environ.get('CORS_ORIGINS') or '*'

    # ── Flask-Mail ────────────────────────────────────────────────
    # Used for parental consent notification emails (VPC flow)
    MAIL_SERVER                     = os.environ.get('MAIL_SERVER')   or 'smtp.gmail.com'
    MAIL_PORT                       = int(os.environ.get('MAIL_PORT') or 587)
    MAIL_USE_TLS                    = True
    MAIL_USE_SSL                    = False
    MAIL_USERNAME                   = os.environ.get('MAIL_USERNAME') or ''
    MAIL_PASSWORD                   = os.environ.get('MAIL_PASSWORD') or ''
    MAIL_DEFAULT_SENDER             = os.environ.get('MAIL_DEFAULT_SENDER') or 'noreply@karengolf.co.ke'

    # ── Flask-Limiter ─────────────────────────────────────────────
    RATELIMIT_DEFAULT               = '200 per day;50 per hour'
    RATELIMIT_STORAGE_URL           = os.environ.get('REDIS_URL') or 'memory://'

    # ── Flask-Caching ─────────────────────────────────────────────
    CACHE_TYPE                      = 'SimpleCache'      # swap to 'RedisCache' in prod
    CACHE_DEFAULT_TIMEOUT           = 300                # 5 minutes

    # ── APScheduler (Background Jobs) ──────────────────────────────
    # Used for daily consent cleanup and nightly handicap recalculation
    SCHEDULER_API_ENABLED           = True
    SCHEDULER_TIMEZONE              = os.environ.get('SCHEDULER_TIMEZONE') or 'UTC'
    SCHEDULER_JOB_DEFAULTS_MAX_INSTANCES = 1


class DevelopmentConfig(Config):
    """
    Local development environment.
    Uses your local PostgreSQL instance.
    DEBUG mode on — shows full error traces.
    """
    DEBUG                    = True
    DEVELOPMENT              = True
    SQLALCHEMY_DATABASE_URI  = postgre_local_base
    SQLALCHEMY_ECHO          = False     # flip to True if you want to see SQL in terminal


class TestingConfig(Config):
    """
    Used by pytest.
    Points to a separate test database so tests never touch dev data.
    """
    TESTING                  = True
    DEBUG                    = True
    SQLALCHEMY_DATABASE_URI  = (
        os.environ.get('TEST_DATABASE_URL')
        or "postgresql://postgres:your_password@localhost/kcc_golf_test"
    )
    # Disable CSRF / rate limiting during tests
    WTF_CSRF_ENABLED         = False
    RATELIMIT_ENABLED        = False
    # Shorten token expiry for test speed
    JWT_ACCESS_TOKEN_EXPIRES  = timedelta(minutes=5)
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(minutes=10)


class ProductionConfig(Config):
    """
    Production environment.
    ALL secrets must come from environment variables — never hardcoded.
    """
    DEBUG                    = False
    DEVELOPMENT              = False
    SQLALCHEMY_DATABASE_URI  = os.environ.get('DATABASE_URL')
    SECRET_KEY               = os.environ.get('SECRET_KEY')
    JWT_SECRET_KEY           = os.environ.get('JWT_SECRET_KEY')
    CACHE_TYPE               = 'RedisCache'
    CACHE_REDIS_URL          = os.environ.get('REDIS_URL')
    RATELIMIT_STORAGE_URL    = os.environ.get('REDIS_URL')


# ─────────────────────────────────────────────────────────────────────────────
#  Config selector
#  main.py imports this and passes it to create_app()
#  Change 'development' to 'production' when deploying
# ─────────────────────────────────────────────────────────────────────────────
config_by_name = {
    'development' : DevelopmentConfig,
    'testing'     : TestingConfig,
    'production'  : ProductionConfig,
}