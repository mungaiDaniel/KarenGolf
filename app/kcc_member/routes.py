from flask import Blueprint, request
from flask_jwt_extended import jwt_required

from app.utils.responses import (
    m_return, SUCCESS, NOT_FOUND_404,
    INVALID_INPUT_422, NO_INPUT_400,
    SERVER_ERROR_500,
)
from app.kcc_member.controllers import KccMemberController
from app.utils.decorators import admin_required

kcc_member_bp = Blueprint('kcc_member', __name__, url_prefix='/kcc-member')


# ─────────────────────────────────────────────────────────────────────────────
#  GET /kcc-member/verify/<kcc_id>
#  Verify a KCC membership number — used during parent registration
#  and consent request flow. OPEN — no auth required intentionally
#  (student submits guardian's KCC ID before parent has an account).
# ─────────────────────────────────────────────────────────────────────────────

@kcc_member_bp.route('/verify/<string:kcc_id>', methods=['GET'])
def verify_kcc_id(kcc_id):
    try:
        result = KccMemberController.verify_kcc_id(kcc_id)
    except ValueError as e:
        return m_return(
            http_code=INVALID_INPUT_422['http_code'],
            code=INVALID_INPUT_422['code'],
            message=str(e)
        )
    except Exception:
        return m_return(
            http_code=SERVER_ERROR_500['http_code'],
            code=SERVER_ERROR_500['code'],
            message="An unexpected error occurred."
        )

    status_code = SUCCESS['http_code'] if result['exists'] else NOT_FOUND_404['http_code']
    return m_return(
        http_code=status_code,
        code=SUCCESS['code'],
        message=result['message'],
        value=result
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /kcc-member/  — list all members (ADMIN only)
# ─────────────────────────────────────────────────────────────────────────────

@kcc_member_bp.route('/', methods=['GET'])
@jwt_required()
@admin_required
def get_all_members():
    limit  = min(int(request.args.get('limit', 100)), 500)
    offset = int(request.args.get('offset', 0))
    try:
        result = KccMemberController.get_all_members(limit, offset)
    except Exception:
        return m_return(
            http_code=SERVER_ERROR_500['http_code'],
            code=SERVER_ERROR_500['code'],
            message="An unexpected error occurred."
        )
    return m_return(
        http_code=SUCCESS['http_code'],
        code=SUCCESS['code'],
        message=SUCCESS['message'],
        value=result
    )