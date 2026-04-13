# app/auth/__init__.py
# Register the Blueprint for the auth module

from flask import Blueprint

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')

# Import routes at the bottom to avoid circular imports
from . import routes