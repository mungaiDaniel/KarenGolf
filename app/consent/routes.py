from flask import Blueprint, request
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt

from app.utils.responses import (
    m_return,
    SUCCESS,
    NOT_FOUND_404,
    ALREADY_EXIST,
    INVALID_INPUT_422,
    NO_INPUT_400,
    PERMISSION_DENIED,
    SERVER_ERROR_500,
)
from app.consent.controllers import ConsentController
from app.utils.decorators import role_required, admin_required

consent_bp = Blueprint('consent', __name__, url_prefix='/consent')


# ─────────────────────────────────────────────────────────────────────────────
#  POST /consent/request
#  Student submits a consent request to their guardian
#  STUDENT only
#
#  Body: { guardian_kcc_id }
#  e.g. { "guardian_kcc_id": "KCC-1042" }
#
#  Responses:
#    201 → request created, guardian notified if they have an account
#    400 → missing guardian_kcc_id
#    403 → not a STUDENT or already verified
#    422 → student is not a minor / invalid input
#    409 → pending request to this guardian already exists
# ─────────────────────────────────────────────────────────────────────────────

@consent_bp.route('/request', methods=['POST'])
@jwt_required()
@role_required(['STUDENT'])
def submit_request():

    student_id = get_jwt_identity()
    data       = request.get_json(silent=True)

    if not data:
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "Request body is required (JSON)."
        )

    if not data.get('guardian_kcc_id', '').strip():
        return m_return(
            http_code = NO_INPUT_400['http_code'],
            code      = NO_INPUT_400['code'],
            message   = "guardian_kcc_id is required."
        )

    try:
        approval = ConsentController.submit_request(student_id, data)

    except ValueError as e:
        msg = str(e)
        if "already exists" in msg.lower() or "pending request" in msg.lower():
            return m_return(
                http_code = ALREADY_EXIST['http_code'],
                code      = ALREADY_EXIST['code'],
                message   = msg
            )
        return m_return(
            http_code = INVALID_INPUT_422['http_code'],
            code      = INVALID_INPUT_422['code'],
            message   = msg
        )

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred while submitting your consent request."
        )

    return m_return(
        http_code = 201,
        code      = SUCCESS['code'],
        message   = (
            f"Consent request sent to guardian '{approval.guardian_kcc_id}'. "
            f"They have {approval.days_remaining} day(s) to respond."
        ),
        value     = approval.to_dict()
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /consent/pending
#  Parent sees all pending consent requests targeting their KCC ID
#  PARENT only — drives the approval widget on their dashboard
#
#  Responses:
#    200 → list of pending requests (may be empty)
#    403 → not a PARENT
#    422 → parent has no KCC ID set
# ─────────────────────────────────────────────────────────────────────────────

@consent_bp.route('/pending', methods=['GET'])
@jwt_required()
@role_required(['PARENT'])
def get_pending_requests():

    parent_id = get_jwt_identity()

    try:
        pending = ConsentController.get_pending_for_parent(parent_id)

    except ValueError as e:
        return m_return(
            http_code = INVALID_INPUT_422['http_code'],
            code      = INVALID_INPUT_422['code'],
            message   = str(e)
        )

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred while fetching consent requests."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = (
            f"{len(pending)} pending consent request(s) require your action."
            if pending else
            "No pending consent requests."
        ),
        value     = pending
    )


# ─────────────────────────────────────────────────────────────────────────────
#  PUT /consent/approve/<approval_id>
#  Parent approves a consent request
#  PARENT only
#
#  Side effects:
#    - Creates parent_child_map record
#    - Sets student.is_consent_verified = True
#    - Sends confirmation email to both parties
#
#  Responses:
#    200 → approved, student account activated
#    403 → not the correct parent / wrong KCC ID
#    404 → request not found
#    422 → already actioned or expired
# ─────────────────────────────────────────────────────────────────────────────

@consent_bp.route('/approve/<string:approval_id>', methods=['PUT'])
@jwt_required()
@role_required(['PARENT'])
def approve_request(approval_id):

    parent_id = get_jwt_identity()

    try:
        result = ConsentController.approve_request(approval_id, parent_id)

    except PermissionError as e:
        return m_return(
            http_code = PERMISSION_DENIED['http_code'],
            code      = PERMISSION_DENIED['code'],
            message   = str(e)
        )

    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            return m_return(
                http_code = NOT_FOUND_404['http_code'],
                code      = NOT_FOUND_404['code'],
                message   = msg
            )
        return m_return(
            http_code = INVALID_INPUT_422['http_code'],
            code      = INVALID_INPUT_422['code'],
            message   = msg
        )

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred while approving the consent request."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = (
            f"Consent approved. "
            f"{result['student']['full_name']}'s account is now active."
        ),
        value     = result
    )


# ─────────────────────────────────────────────────────────────────────────────
#  PUT /consent/deny/<approval_id>
#  Parent denies a consent request
#  PARENT only
#
#  Body (optional): { rejection_reason }
#
#  Side effects:
#    - Sets status = REJECTED
#    - Student account remains locked
#    - Sends denial notification to student
#
#  Responses:
#    200 → denied
#    403 → wrong parent
#    404 → request not found
#    422 → already actioned
# ─────────────────────────────────────────────────────────────────────────────

@consent_bp.route('/deny/<string:approval_id>', methods=['PUT'])
@jwt_required()
@role_required(['PARENT'])
def deny_request(approval_id):

    parent_id = get_jwt_identity()
    data      = request.get_json(silent=True) or {}
    reason    = data.get('rejection_reason', '').strip() or None

    try:
        result = ConsentController.deny_request(
            approval_id      = approval_id,
            parent_id        = parent_id,
            rejection_reason = reason,
        )

    except PermissionError as e:
        return m_return(
            http_code = PERMISSION_DENIED['http_code'],
            code      = PERMISSION_DENIED['code'],
            message   = str(e)
        )

    except ValueError as e:
        msg = str(e)
        if "not found" in msg.lower():
            return m_return(
                http_code = NOT_FOUND_404['http_code'],
                code      = NOT_FOUND_404['code'],
                message   = msg
            )
        return m_return(
            http_code = INVALID_INPUT_422['http_code'],
            code      = INVALID_INPUT_422['code'],
            message   = msg
        )

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred while denying the consent request."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = "Consent request denied.",
        value     = result
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /consent/status
#  Student checks their own consent status
#  STUDENT only
#
#  Responses:
#    200 → consent status + all requests + verified parents
# ─────────────────────────────────────────────────────────────────────────────

@consent_bp.route('/status', methods=['GET'])
@jwt_required()
@role_required(['STUDENT'])
def get_my_status():

    student_id = get_jwt_identity()

    try:
        status = ConsentController.get_student_status(student_id)

    except ValueError as e:
        return m_return(
            http_code = NOT_FOUND_404['http_code'],
            code      = NOT_FOUND_404['code'],
            message   = str(e)
        )

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred while fetching your consent status."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = (
            "Account verified." if status['is_consent_verified']
            else "Account pending parental consent."
        ),
        value     = status
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /consent/my-children
#  Parent views all their verified children
#  PARENT only
#
#  Responses:
#    200 → list of children with profiles + handicap index
# ─────────────────────────────────────────────────────────────────────────────

@consent_bp.route('/my-children', methods=['GET'])
@jwt_required()
@role_required(['PARENT'])
def get_my_children():

    parent_id = get_jwt_identity()

    try:
        children = ConsentController.get_parent_children(parent_id)

    except ValueError as e:
        return m_return(
            http_code = INVALID_INPUT_422['http_code'],
            code      = INVALID_INPUT_422['code'],
            message   = str(e)
        )

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred while fetching your children's profiles."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = SUCCESS['message'],
        value     = {
            'total'   : len(children),
            'children': children,
        }
    )


# ─────────────────────────────────────────────────────────────────────────────
#  GET /consent/admin/pending
#  Admin oversight — all unresolved consent requests across the platform
#  ADMIN only
#
#  Query params:
#    include_expired  bool  optional  default false
#
#  Responses:
#    200 → list of all pending requests
#    403 → not ADMIN
# ─────────────────────────────────────────────────────────────────────────────

@consent_bp.route('/admin/pending', methods=['GET'])
@jwt_required()
@admin_required
def admin_get_all_pending():

    include_expired = (
        request.args.get('include_expired', 'false').lower() == 'true'
    )

    try:
        pending = ConsentController.get_all_pending(
            include_expired=include_expired
        )

    except Exception:
        return m_return(
            http_code = SERVER_ERROR_500['http_code'],
            code      = SERVER_ERROR_500['code'],
            message   = "An unexpected error occurred while fetching pending requests."
        )

    return m_return(
        http_code = SUCCESS['http_code'],
        code      = SUCCESS['code'],
        message   = f"{len(pending)} pending consent request(s) platform-wide.",
        value     = pending
    )