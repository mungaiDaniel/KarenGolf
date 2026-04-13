from flask import Blueprint

handicap_bp = Blueprint('handicap', __name__, url_prefix='/handicap')

from . import routes  # noqa: F401, E402