from flask import Blueprint, request
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.utils.responses import (
    m_return, SUCCESS, NOT_FOUND_404, ALREADY_EXIST,
    INVALID_INPUT_422, NO_INPUT_400, PERMISSION_DENIED, SERVER_ERROR_500,
)
from app.tournament.controllers import TournamentController
from app.utils.decorators import role_required, consent_required, admin_required

tournament_bp = Blueprint('tournament', __name__, url_prefix='/tournament')


@tournament_bp.route('/', methods=['POST'])
@jwt_required()
@role_required(['COACH', 'ADMIN'])
def create_tournament():
    creator_id = get_jwt_identity()
    data = request.get_json(silent=True)
    if not data:
        return m_return(http_code=NO_INPUT_400['http_code'],
                        code=NO_INPUT_400['code'], message="Body required.")
    try:
        t = TournamentController.create_tournament(creator_id, data)
    except ValueError as e:
        return m_return(http_code=INVALID_INPUT_422['http_code'],
                        code=INVALID_INPUT_422['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=201, code=SUCCESS['code'],
                    message="Tournament created.", value=t.to_dict())


@tournament_bp.route('/', methods=['GET'])
@jwt_required()
def get_tournaments():
    academy_id    = request.args.get('academy_id', None)
    upcoming_only = request.args.get('upcoming_only', 'true').lower() == 'true'
    try:
        tournaments = TournamentController.get_all(academy_id, upcoming_only)
    except ValueError as e:
        return m_return(http_code=INVALID_INPUT_422['http_code'],
                        code=INVALID_INPUT_422['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=SUCCESS['http_code'], code=SUCCESS['code'],
                    message=SUCCESS['message'], value=tournaments)


@tournament_bp.route('/<string:tournament_id>', methods=['GET'])
@jwt_required()
def get_tournament(tournament_id):
    try:
        t = TournamentController.get_tournament(tournament_id)
    except ValueError as e:
        return m_return(http_code=NOT_FOUND_404['http_code'],
                        code=NOT_FOUND_404['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=SUCCESS['http_code'], code=SUCCESS['code'],
                    message=SUCCESS['message'], value=t.to_dict())


@tournament_bp.route('/<string:tournament_id>/enter', methods=['POST'])
@jwt_required()
@consent_required
@role_required(['STUDENT'])
def enter_tournament(tournament_id):
    student_id = get_jwt_identity()
    try:
        entry = TournamentController.enter_tournament(tournament_id, student_id)
    except PermissionError as e:
        return m_return(http_code=PERMISSION_DENIED['http_code'],
                        code=PERMISSION_DENIED['code'], message=str(e))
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
                    message="Tournament entry confirmed.", value=entry)


@tournament_bp.route('/<string:tournament_id>/entries', methods=['GET'])
@jwt_required()
@role_required(['COACH', 'ADMIN'])
def get_entries(tournament_id):
    try:
        entries = TournamentController.get_entries(tournament_id)
    except ValueError as e:
        return m_return(http_code=NOT_FOUND_404['http_code'],
                        code=NOT_FOUND_404['code'], message=str(e))
    except Exception:
        return m_return(http_code=SERVER_ERROR_500['http_code'],
                        code=SERVER_ERROR_500['code'],
                        message="Unexpected error.")
    return m_return(http_code=SUCCESS['http_code'], code=SUCCESS['code'],
                    message=SUCCESS['message'],
                    value={'entries': entries, 'total': len(entries)})