"""
Evaluation module - level assessments and coach feedback.

Handles:
  - Student level progression (Levels 1–8, KGU Junior Development Track)
  - Coach evaluation submissions with technical metrics per level
  - Anonymous coach rating submissions (1–5 stars)
  - Progression tracking and advancement logic
  - Coach feedback dashboard with anonymity enforcement
"""
from flask import Blueprint

evaluation_bp = Blueprint('evaluation', __name__, url_prefix='/evaluation')
