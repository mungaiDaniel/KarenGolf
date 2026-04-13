"""Tournament module - tournament management and leaderboards."""
from flask import Blueprint
tournament_bp = Blueprint('tournament', __name__, url_prefix='/tournament')
