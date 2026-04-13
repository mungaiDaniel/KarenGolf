from flask import Blueprint, request
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.utils.responses import (
    m_return, SUCCESS, NOT_FOUND_404, INVALID_INPUT_422,
    NO_INPUT_400, SERVER_ERROR_500,
)
from app.announcement.controllers import AnnouncementController
from app.utils.decorators import role_required, admin_required

announcement_bp = Blueprint('announcement', __name__, url_prefix='/announcement')


@announcement_bp.route('/public', methods=['GET'])
def get_public():
    """No auth — used on the public landing page."""
    limit = min(int(request.args.get('limit', 10)), 50)
    try:
        anns = AnnouncementController.get_public(limit)
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=SUCCESS['http_code'], code=SUCCESS['code'],
                    message=SUCCESS['message'], value=anns)


@announcement_bp.route('/academy/<string:academy_id>', methods=['GET'])
@jwt_required()
def get_academy_feed(academy_id):
    limit = min(int(request.args.get('limit', 30)), 100)
    try:
        anns = AnnouncementController.get_academy_feed(academy_id, limit)
    except ValueError as e:
        return m_return(http_code=INVALID_INPUT_422['http_code'],
                        code=INVALID_INPUT_422['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=SUCCESS['http_code'], code=SUCCESS['code'],
                    message=SUCCESS['message'], value=anns)


@announcement_bp.route('/', methods=['POST'])
@jwt_required()
@role_required(['COACH', 'ADMIN'])
def create_announcement():
    author_id = get_jwt_identity()
    data = request.get_json(silent=True)
    if not data:
        return m_return(http_code=NO_INPUT_400['http_code'],
                        code=NO_INPUT_400['code'], message="Body required.")
    try:
        ann = AnnouncementController.create(author_id, data)
    except ValueError as e:
        return m_return(http_code=INVALID_INPUT_422['http_code'],
                        code=INVALID_INPUT_422['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=201, code=SUCCESS['code'],
                    message="Announcement published.", value=ann.to_dict())


@announcement_bp.route('/<string:announcement_id>', methods=['DELETE'])
@jwt_required()
@admin_required
def delete_announcement(announcement_id):
    try:
        AnnouncementController.delete(announcement_id)
    except ValueError as e:
        return m_return(http_code=NOT_FOUND_404['http_code'],
                        code=NOT_FOUND_404['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=SUCCESS['http_code'], code=SUCCESS['code'],
                    message="Announcement removed.")