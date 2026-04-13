# app/extensions.py
# Single place to initialize all Flask extensions

from flask_jwt_extended import JWTManager
from flask_cors import CORS
from flask_mail import Mail
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_caching import Cache
from apscheduler.schedulers.background import BackgroundScheduler

# Database
# IMPORTANT:
# Your models/controllers import `db` from `app.database.database`.
# We must reuse the same SQLAlchemy instance here, otherwise
# `db.create_all()` won't see the model metadata and tables won't be created.
from app.database.database import db

# JWT
jwt = JWTManager()

# CORS
cors = CORS()

# Mail
mail = Mail()

# Rate Limiter
limiter = Limiter(key_func=get_remote_address)

# Caching
cache = Cache()

# Scheduler
scheduler = BackgroundScheduler()