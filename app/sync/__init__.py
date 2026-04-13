"""
app/sync/__init__.py
"""
from flask import Blueprint

sync_bp = Blueprint('sync', __name__, url_prefix='/api/v1/sync')

from . import routes  # noqa: F401, E402

