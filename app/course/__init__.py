# app/course/__init__.py
from flask import Blueprint
course_bp = Blueprint('course', __name__, url_prefix='/course')
from . import routes