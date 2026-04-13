"""
Scorecard module - WHS 2024 round submission and handicap tracking.

Handles:
  - Round submission (POST /scorecard/sync)
  - Scorecard history (GET /scorecard/history)
  - Anomaly detection and coach review workflow
  - Handicap index updates via WHS engine
"""
from flask import Blueprint
scorecard_bp = Blueprint('scorecard', __name__, url_prefix='/scorecard')
from . import routes # noqa: F401, E402
