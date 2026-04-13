from flask import Blueprint, request, Response
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt

from app.utils.responses import (
    m_return, SUCCESS, NOT_FOUND_404, ALREADY_EXIST,
    INVALID_INPUT_422, NO_INPUT_400, PERMISSION_DENIED, SERVER_ERROR_500,
)
from app.event.controllers import EventController
from app.utils.decorators import role_required, consent_required

event_bp = Blueprint('event', __name__, url_prefix='/event')


@event_bp.route('/', methods=['POST'])
@jwt_required()
@role_required(['COACH', 'ADMIN'])
def create_event():
    creator_id = get_jwt_identity()
    data = request.get_json(silent=True)
    if not data:
        return m_return(http_code=NO_INPUT_400['http_code'],
                        code=NO_INPUT_400['code'], message="Body required.")
    try:
        event = EventController.create_event(creator_id, data)
    except ValueError as e:
        return m_return(http_code=INVALID_INPUT_422['http_code'],
                        code=INVALID_INPUT_422['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error creating event.")
    return m_return(http_code=201, code=SUCCESS['code'],
                    message="Event created.", value=event.to_dict())


@event_bp.route('/academy/<string:academy_id>', methods=['GET'])
@jwt_required()
def get_academy_events(academy_id):
    upcoming_only = request.args.get('upcoming_only', 'true').lower() == 'true'
    limit = min(int(request.args.get('limit', 50)), 200)
    try:
        events = EventController.get_academy_events(
            academy_id, upcoming_only, limit
        )
    except ValueError as e:
        return m_return(http_code=NOT_FOUND_404['http_code'],
                        code=NOT_FOUND_404['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=SUCCESS['http_code'], code=SUCCESS['code'],
                    message=SUCCESS['message'], value=events)


@event_bp.route('/<string:event_id>', methods=['GET'])
@jwt_required()
def get_event(event_id):
    try:
        event = EventController.get_event(event_id)
    except ValueError as e:
        return m_return(http_code=NOT_FOUND_404['http_code'],
                        code=NOT_FOUND_404['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=SUCCESS['http_code'], code=SUCCESS['code'],
                    message=SUCCESS['message'], value=event.to_dict())


@event_bp.route('/<string:event_id>', methods=['PATCH'])
@jwt_required()
@role_required(['COACH', 'ADMIN'])
def update_event(event_id):
    data = request.get_json(silent=True) or {}
    try:
        event = EventController.update_event(event_id, data)
    except ValueError as e:
        return m_return(http_code=NOT_FOUND_404['http_code'],
                        code=NOT_FOUND_404['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=SUCCESS['http_code'], code=SUCCESS['code'],
                    message="Event updated.", value=event.to_dict())


@event_bp.route('/<string:event_id>', methods=['DELETE'])
@jwt_required()
@role_required(['COACH', 'ADMIN'])
def delete_event(event_id):
    try:
        EventController.delete_event(event_id)
    except ValueError as e:
        return m_return(http_code=NOT_FOUND_404['http_code'],
                        code=NOT_FOUND_404['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=SUCCESS['http_code'], code=SUCCESS['code'],
                    message="Event cancelled.")


@event_bp.route('/<string:event_id>/rsvp', methods=['POST'])
@jwt_required()
@consent_required
@role_required(['STUDENT'])
def rsvp(event_id):
    student_id = get_jwt_identity()
    try:
        rsvp_obj = EventController.rsvp(event_id, student_id)
    except ValueError as e:
        msg = str(e)
        if "already" in msg.lower():
            return m_return(http_code=ALREADY_EXIST['http_code'],
                            code=ALREADY_EXIST['code'], message=msg)
        return m_return(http_code=NOT_FOUND_404['http_code'],
                        code=NOT_FOUND_404['code'], message=msg)
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=201, code=SUCCESS['code'],
                    message="RSVP confirmed.", value=rsvp_obj.to_dict())


@event_bp.route('/<string:event_id>/rsvp', methods=['DELETE'])
@jwt_required()
@role_required(['STUDENT'])
def cancel_rsvp(event_id):
    student_id = get_jwt_identity()
    try:
        EventController.cancel_rsvp(event_id, student_id)
    except ValueError as e:
        return m_return(http_code=NOT_FOUND_404['http_code'],
                        code=NOT_FOUND_404['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=SUCCESS['http_code'], code=SUCCESS['code'],
                    message="RSVP cancelled.")


@event_bp.route('/<string:event_id>/attendance', methods=['POST'])
@jwt_required()
@role_required(['COACH', 'ADMIN'])
def save_attendance(event_id):
    coach_id = get_jwt_identity()
    data = request.get_json(silent=True) or {}
    attendance_data = data.get('attendance', [])
    if not attendance_data:
        return m_return(http_code=NO_INPUT_400['http_code'],
                        code=NO_INPUT_400['code'],
                        message="attendance list is required.")
    try:
        result = EventController.bulk_save_attendance(
            event_id, coach_id, attendance_data
        )
    except ValueError as e:
        return m_return(http_code=NOT_FOUND_404['http_code'],
                        code=NOT_FOUND_404['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=SUCCESS['http_code'], code=SUCCESS['code'],
                    message=f"{result['saved']} attendance records saved.",
                    value=result)


@event_bp.route('/<string:event_id>/attendance', methods=['GET'])
@jwt_required()
@role_required(['COACH', 'ADMIN'])
def get_attendance(event_id):
    try:
        records = EventController.get_attendance(event_id)
    except ValueError as e:
        return m_return(http_code=NOT_FOUND_404['http_code'],
                        code=NOT_FOUND_404['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=SUCCESS['http_code'], code=SUCCESS['code'],
                    message=SUCCESS['message'], value=records)


@event_bp.route('/<string:event_id>/calendar.ics', methods=['GET'])
@jwt_required()
def download_ics(event_id):
    """Download a .ics calendar file for an event."""
    try:
        ics_bytes = EventController.generate_ics(event_id)
    except ValueError as e:
        return m_return(http_code=NOT_FOUND_404['http_code'],
                        code=NOT_FOUND_404['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Could not generate calendar file.")
    return Response(
        ics_bytes,
        mimetype='text/calendar',
        headers={
            'Content-Disposition':
                f'attachment; filename="kcc-event-{event_id[:8]}.ics"'
        }
    )