"""
Event module - scheduled events, attendance, calendar sync.

Handles:
  - Event creation and management
  - Student RSVP workflow
  - Attendance tracking
  - .ics calendar file export
"""
from flask import Blueprint

event_bp = Blueprint('event', __name__, url_prefix='/event')
